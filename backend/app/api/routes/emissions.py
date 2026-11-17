"""Administrative emission views; separate from the public air-quality projection."""
from typing import Annotated, Literal
from fastapi import Depends, APIRouter, Query, Request
from app.api.routes.gold import checked
from app.repositories.gold.emissions import EmissionsRepository

from app.api.auth import require_admin
from app.repositories.live import LiveUnavailable
from app.core.http_cache import conditional_model

router = APIRouter(prefix='/admin/emissions', tags=['admin-emissions'], dependencies=[Depends(require_admin)])
Pollutant = Literal['co2', 'pm2_5', 'so2']
Release = Annotated[str | None, Query(pattern=r'^[a-f0-9]{64}$')]
Sector = Annotated[str | None, Query(pattern=r'^[a-z0-9-]{1,100}$')]


def repository(request):
    base = request.app.state.gold_repository
    from app.repositories.history import HistoryRepository
    return EmissionsRepository(HistoryRepository(base.client))


@router.get('/catalog')
def catalog(request: Request):
    return conditional_model(request,checked(repository(request).catalog))


@router.get('/overview')
def overview(request: Request, pollutant: Pollutant = 'co2', period_type: Literal['month', 'year'] = 'month',
             year: Annotated[int, Query(ge=1900, le=2200)] = 2026,
             sector: Sector = None, release_id: Release = None):
    return conditional_model(request,checked(repository(request).overview, pollutant, period_type, year, sector, release_id))


@router.get('/sources')
def sources(request: Request, pollutant: Pollutant = 'co2',
            year: Annotated[int, Query(ge=1900, le=2200)] = 2026,
            source_type: Literal['point-source', 'gadm-aggregation'] = 'point-source',
            sector: Sector = None, search: Annotated[str, Query(max_length=100)] = '',
            page: Annotated[int, Query(ge=0, le=1000)] = 0,
            page_size: Annotated[int, Query(ge=1, le=100)] = 25, release_id: Release = None):
    data = checked(repository(request).sources, pollutant, year, source_type, sector, search, page, page_size, release_id)
    geography = None
    if source_type == 'point-source' and year >= 2026 and any(EmissionsRepository._point(row) for row in data['rows']):
        try:
            geography = request.app.state.live_service.geography
        except LiveUnavailable:
            pass
    return conditional_model(request,EmissionsRepository.annotate_provinces(data, geography))
