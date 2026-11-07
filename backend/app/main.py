import logging
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.gzip import GZipMiddleware

from app.api.router import api_router
from app.core.config import Settings
from app.repositories.base import DashboardRepository, DataSourceUnavailable
from app.repositories.factory import create_dashboard_repository
from app.services.dashboard import DashboardService


def create_app(
    settings: Settings | None = None,
    dashboard_repository: DashboardRepository | None = None,
) -> FastAPI:
    settings = settings if settings is not None else Settings.from_env()
    repository = (
        dashboard_repository if dashboard_repository is not None
        else create_dashboard_repository(settings)
    )
    @asynccontextmanager
    async def lifespan(application):
        live = application.state.live_service
        hub = application.state.live_realtime
        loop = asyncio.get_running_loop()
        # Relay subscribers receive a second reconciliation hint only after the
        # verified generation is atomically published, closing the cache race.
        live.cache.on_publish = lambda source: loop.call_soon_threadsafe(hub._publish, 'ready', {'source': source})
        async def monitor():
            while True:
                for source in ('waqi', 'api_ninjas'):
                    live.cache.schedule(source)
                await asyncio.sleep(min(5, settings.live_cache_seconds))
        task = asyncio.create_task(monitor()) if settings.live_database_url else None
        try:
            yield
        finally:
            live.cache.on_publish = None
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            if hub.task:
                hub.task.cancel()
                try:
                    await hub.task
                except asyncio.CancelledError:
                    pass
            live.cache.close()

    application = FastAPI(title="Air Quality API", version="0.1.0", lifespan=lifespan)
    from app.repositories.live import LiveRepository, LiveUnavailable
    from app.services.live.service import LiveService
    logging.getLogger(__name__).info("Live configuration: %s", settings.live_configuration())
    from app.services.live.realtime import LiveRealtimeHub
    application.state.live_service = LiveService(LiveRepository(settings), settings)
    application.state.live_realtime = LiveRealtimeHub(settings, application.state.live_service.cache.notice)
    application.state.dashboard_data_source = settings.dashboard_data_source
    application.state.auth_settings = settings
    application.state.dashboard_service = DashboardService(repository)
    from app.repositories.gold.client import TrinoClient
    from app.repositories.gold.serving import GoldServingRepository
    application.state.gold_schema = settings.gold_schema
    application.state.gold_repository = GoldServingRepository(
        TrinoClient(settings.gold_trino_uri, settings.gold_trino_user),
        settings.gold_schema, settings.gold_channel,
    )
    application.add_middleware(GZipMiddleware, minimum_size=1000)
    application.include_router(api_router)

    @application.exception_handler(LiveUnavailable)
    async def live_unavailable(request: Request, exc: LiveUnavailable) -> JSONResponse:
        logging.getLogger(__name__).warning("Live request failed: %s", exc.code)
        return JSONResponse(status_code=503, headers={"Cache-Control": "no-store"}, content={"detail": "Supabase Live is unavailable. Please retry or open Historical Analysis.", "code": exc.code})

    @application.exception_handler(DataSourceUnavailable)
    async def source_unavailable(
        request: Request, exc: DataSourceUnavailable,
    ) -> JSONResponse:
        logging.getLogger(__name__).warning("Dashboard data source unavailable", exc_info=exc)
        return JSONResponse(
            status_code=503,
            content={"detail": "Gold chưa sẵn sàng: không có publication hợp lệ hoặc không kết nối được Trino. Vui lòng thử lại."},
        )

    return application


app = create_app()
