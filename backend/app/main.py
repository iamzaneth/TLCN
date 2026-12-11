import logging
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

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
            live.repository.close()
            application.state.auth_http.close()

    application = FastAPI(title="Air Quality API", version="0.1.0", lifespan=lifespan)
    from app.services.chatbot import ChatbotService
    application.state.chatbot = ChatbotService(settings)
    from app.repositories.live import LiveRepository, LiveUnavailable
    from app.services.live.service import LiveService
    logging.getLogger(__name__).info("Live configuration: %s", settings.live_configuration())
    from app.services.live.realtime import LiveRealtimeHub
    application.state.live_service = LiveService(LiveRepository(settings), settings)
    application.state.live_realtime = LiveRealtimeHub(settings, application.state.live_service.cache.notice)
    application.state.dashboard_data_source = settings.dashboard_data_source
    application.state.auth_settings = settings
    import httpx
    from app.core.result_cache import ResultCache
    from app.core.http_cache import ConditionalJSON, NegotiatedGZipMiddleware
    application.state.dashboard_http = ConditionalJSON()
    application.state.auth_http = httpx.Client(timeout=8, limits=httpx.Limits(max_connections=16,max_keepalive_connections=8,keepalive_expiry=60))
    # Only simultaneous identity checks share work; completed authorization
    # decisions are never retained between requests.
    application.state.auth_flights = ResultCache()
    application.state.dashboard_service = DashboardService(repository)
    from app.repositories.gold.client import TrinoClient
    from app.repositories.history import HistoryRepository
    history = getattr(repository,'history',None)
    application.state.gold_repository = HistoryRepository(history.client if history is not None else TrinoClient(settings.gold_trino_uri, settings.gold_trino_user))
    from app.services.expert_cache import ExpertAnalysisService
    application.state.expert_analysis = ExpertAnalysisService(application.state.dashboard_service, application.state.gold_repository)
    application.add_middleware(NegotiatedGZipMiddleware, minimum_size=1000)
    application.include_router(api_router)

    @application.exception_handler(LiveUnavailable)
    async def live_unavailable(request: Request, exc: LiveUnavailable) -> JSONResponse:
        logging.getLogger(__name__).warning("Live request failed: %s", exc.code)
        return JSONResponse(status_code=503, headers={"Cache-Control": "no-store"}, content={"detail": "Supabase Live is unavailable. Please retry or open Historical Analysis.", "code": exc.code})

    @application.exception_handler(DataSourceUnavailable)
    async def source_unavailable(
        request: Request, exc: DataSourceUnavailable,
    ) -> JSONResponse:
        logging.getLogger(__name__).warning("Dashboard data source unavailable: %s", exc.code)
        return JSONResponse(
            status_code=503,
            headers={"Cache-Control": "no-store"},
            content={"detail": "Gold chưa sẵn sàng: không có publication hợp lệ hoặc không kết nối được Trino. Vui lòng thử lại.", "code": exc.code},
        )

    return application


app = create_app()
