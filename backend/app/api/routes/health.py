from fastapi import APIRouter, Request, Response
from typing import Literal

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get('/health/ready')
def readiness(request: Request, response: Response, mode: Literal['all','history','live']='all'):
    from app.repositories.base import DataSourceUnavailable
    checks={}
    if mode in ('all','history'):
        try:
            request.app.state.gold_repository.resolve()
            checks['history']='ready'
        except DataSourceUnavailable:
            checks['history']='unavailable'
    live=request.app.state.live_service
    if mode=='live' or mode=='all' and live.settings.live_database_url:
        checks['live']='ready' if any(c['generation'] and c['state'] in ('ready','refreshing') for c in live.cache.diagnostics().values()) else 'loading_or_degraded'
    ready=all(state=='ready' for state in checks.values())
    response.headers['Cache-Control']='no-store'
    response.status_code=200 if ready else 503
    return dict(status='ready' if ready else 'not_ready',checks=checks)
