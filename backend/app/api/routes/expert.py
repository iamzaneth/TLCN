from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from app.api.auth import require_expert
from app.api.dependencies import get_dashboard_service
from app.repositories.base import DataSourceUnavailable
from app.services.temporal import DashboardQuery, InvalidDashboardQuery
from app.services.expert import ExpertQuery, analyze, VERSION, metric_catalog

router = APIRouter(prefix='/expert', tags=['expert'], dependencies=[Depends(require_expert)])


def read(request, service, query):
    if request.app.state.dashboard_data_source != 'gold':
        raise HTTPException(503, 'Expert requires published Gold data; no demo fallback')
    try:
        return service.get_dashboard(query)
    except (ValueError, InvalidDashboardQuery) as exc:
        raise HTTPException(422, str(exc)) from None
    except DataSourceUnavailable:
        raise HTTPException(503, 'Published analytical source unavailable') from None


@router.get('/catalog')
def catalog(request: Request, response: Response, service=Depends(get_dashboard_service)):
    response.headers['Cache-Control'] = 'no-store'
    data = read(request, service, DashboardQuery('monthly', source='cams'))
    meta = data.metadata
    if not meta or not meta.published_timeline_id or meta.source.lower() != 'cams':
        raise HTTPException(503, 'No published CAMS catalog')
    zone = ZoneInfo('Asia/Ho_Chi_Minh')
    start = datetime.fromisoformat(meta.observation_start.replace('Z', '+00:00')).astimezone(zone).date().isoformat() if meta.observation_start else meta.start
    end = (datetime.fromisoformat(meta.observation_end.replace('Z', '+00:00')).astimezone(zone)-timedelta(microseconds=1)).date().isoformat() if meta.observation_end else meta.end
    return dict(source='cams',cadences=['monthly'],timeline=meta.published_timeline_id,method=VERSION,
        start=start,end=end,
        locations=[dict(code=p.province_code,name=p.province_name) for p in data.province_snapshots],
        metrics={m:v.model_dump(by_alias=True) for m,v in metric_catalog(meta).items() if v.unit},
        limitations=['Phân tích giá trị tháng từ CAMS. AQI tháng = trung bình AQI ngày hợp lệ; AQI năm = trung bình các AQI ngày hợp lệ, mỗi ngày trọng số bằng nhau. Kỳ thiếu chỉ phản ánh các tháng có dữ liệu trong khoảng chọn.'])


@router.post('/analysis')
def analysis(query: ExpertQuery, request: Request, response: Response, service=Depends(get_dashboard_service)):
    response.headers['Cache-Control'] = 'no-store'
    data = read(request, service, DashboardQuery('monthly', query.start.isoformat(), query.end.isoformat(), source=query.source, timeline_id=query.timeline_id))
    try:
        return analyze(data, query)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.get('/standards')
def standards():
    """Share the verified registry without exposing Admin diagnostic endpoints."""
    from app.services.exceedances.registry import CATALOG, REGULATION, VERSION
    return dict(regulation=REGULATION, version=VERSION, thresholds=CATALOG,
                historical_regulations_verified=False)
