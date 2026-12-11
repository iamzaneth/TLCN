from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Query

from app.api.auth import require_admin
from app.api.dependencies import get_dashboard_service
from app.repositories.dashboard import DASHBOARD_METRICS
from app.schemas.dashboard import AdminDashboardData, DashboardData
from app.schemas.priorities import PrioritiesResponse
from app.services.dashboard import DashboardService
from app.services.temporal import DashboardQuery, InvalidDashboardQuery, Resolution, utc_bound

router = APIRouter(tags=["dashboard"])


@router.get('/admin/priorities', response_model=PrioritiesResponse, dependencies=[Depends(require_admin)])
def admin_priorities(request: Request, year: Annotated[int | None, Query(ge=1900, le=2200)] = None):
    from app.repositories.priorities import priorities
    from app.api.routes.gold import checked
    return checked(priorities, request.app.state.gold_repository, year)


def dashboard_query(request: Request, resolution: Resolution | None = None, start: str | None = None, end: str | None = None,
                    source: str | None = None,series_id: str | None = None,method_version: str | None = None,
                    applicability_profile: str | None = None,compatibility_id: str | None = None,timeline_id: str | None = None,
                    province_code: Annotated[str | None, Query(pattern=r'^\d{2}$')] = None,
                    metric: Annotated[list[str] | None, Query(max_length=24)] = None,
                    view: Annotated[str | None, Query(pattern='^snapshot$')] = None):
    selected = resolution or "hourly"
    filters=dict(source=source,series_id=series_id,method_version=method_version,applicability_profile=applicability_profile,compatibility_id=compatibility_id,timeline_id=timeline_id)
    if request.app.state.dashboard_data_source!='gold' and any(filters.values()):
        raise HTTPException(422,'Source/semantic selection requires Gold mode')
    if any(name not in DASHBOARD_METRICS for name in metric or ()):
        raise HTTPException(422, 'Unknown dashboard metric')
    if view and (source or 'cams') != 'cams':
        raise HTTPException(422, 'Snapshot projection requires CAMS')
    query = DashboardQuery(selected, start, end,**filters,province_codes=(province_code,) if province_code else (),
                           metrics=tuple(DASHBOARD_METRICS[name] for name in metric or ()), snapshot_only=bool(view))
    try:
        for value in (start, end):
            if value:
                utc_bound(value)
        if start and end:
            query.bounds(end)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return query


@router.get(
    "/dashboard",
    response_model=DashboardData,
    response_model_exclude_unset=True,
    responses={503: {"description": "The configured data source is unavailable"}},
)
def get_dashboard(
    request: Request,
    service: Annotated[DashboardService, Depends(get_dashboard_service)],
    query: Annotated[DashboardQuery, Depends(dashboard_query)],
) -> DashboardData:
    try:
        from time import perf_counter
        start = perf_counter()
        response = request.app.state.dashboard_http.response(request, service.get_dashboard_payload(query))
        response.headers['Server-Timing'] = f'dashboard;dur={(perf_counter() - start) * 1000:.1f}'
        return response
    except (InvalidDashboardQuery, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get(
    "/admin/dashboard",
    dependencies=[Depends(require_admin)],
    response_model=AdminDashboardData,
    response_model_exclude_unset=True,
    responses={503: {"description": "The configured data source is unavailable"}},
)
def get_admin_dashboard(
    request: Request,
    service: Annotated[DashboardService, Depends(get_dashboard_service)],
    query: Annotated[DashboardQuery, Depends(dashboard_query)],
) -> AdminDashboardData:
    try:
        from time import perf_counter
        start = perf_counter()
        response = request.app.state.dashboard_http.response(request, service.get_dashboard_payload(query,admin=True))
        response.headers['Server-Timing'] = f'dashboard;dur={(perf_counter() - start) * 1000:.1f}'
        return response
    except (InvalidDashboardQuery, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get('/dashboard/analytics')
def get_analytics(
    request: Request,
    service: Annotated[DashboardService, Depends(get_dashboard_service)],
    province_code: str = 'all', metric: str = 'pm25', year: int | None = None,
    month: int | None = None, start_date: str | None = None, end_date: str | None = None,
    provinceCode: str | None = None, startDate: str | None = None, endDate: str | None = None,
    resolution: Resolution | None = None, start: str | None = None, end: str | None = None,
):
    from app.services.analytics import AnalyticsQuery
    from pydantic import ValidationError
    try:
        query = AnalyticsQuery(province_code=provinceCode or province_code, metric=metric,
                               year=year, month=month, start_date=startDate or start_date,
                               end_date=endDate or end_date)
        temporal = None
        if resolution or start or end:
            temporal = DashboardQuery(resolution or "hourly", start, end)
            for value in (start, end):
                if value:
                    utc_bound(value)
        return service.get_analytics(query, temporal)
    except (InvalidDashboardQuery, ValueError, ValidationError) as exc:
        raise HTTPException(422, str(exc)) from exc
