from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from app.api.auth import require_expert
from app.api.dependencies import get_dashboard_service
from app.repositories.base import DataSourceUnavailable
from app.services.expert import ExpertQuery, VERSION
from app.core.http_cache import conditional_model

router = APIRouter(prefix='/expert', tags=['expert'], dependencies=[Depends(require_expert)])


@router.get('/catalog')
def catalog(request: Request, response: Response, service=Depends(get_dashboard_service)):
    if request.app.state.dashboard_data_source!='gold':raise HTTPException(503,'Published Gold is required')
    try:data=service.get_expert_catalog()
    except DataSourceUnavailable:raise HTTPException(503,'No published CAMS catalog') from None
    return conditional_model(request,dict(data,method=VERSION,
        limitations=['Phân tích giá trị tháng từ CAMS. AQI tháng = trung bình AQI ngày hợp lệ; AQI năm = trung bình các AQI ngày hợp lệ, mỗi ngày trọng số bằng nhau. Kỳ thiếu chỉ phản ánh các tháng có dữ liệu trong khoảng chọn.']))


@router.post('/analysis')
def analysis(query: ExpertQuery, request: Request, view: Literal['full', 'series', 'correlation'] = 'full',
             profile=Depends(require_expert)):
    if request.app.state.dashboard_data_source != 'gold':
        raise HTTPException(503, 'Expert requires published Gold data; no demo fallback')
    try:
        compress = 'gzip' in request.headers.get('accept-encoding', '').lower()
        payload = request.app.state.expert_analysis.payload(query, (profile['id'], profile['role']), view, compress=compress)
        headers = {'Cache-Control': 'no-store', 'Vary': 'Accept-Encoding'}
        if compress: headers['Content-Encoding'] = 'gzip'
        return Response(payload, media_type='application/json', headers=headers)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except DataSourceUnavailable:
        raise HTTPException(503, 'Published analytical source unavailable') from None


@router.get('/standards')
def standards():
    """Share the verified registry without exposing Admin diagnostic endpoints."""
    from app.services.exceedances.registry import CATALOG, REGULATION, VERSION
    return dict(regulation=REGULATION, version=VERSION, thresholds=CATALOG,
                historical_regulations_verified=False)
