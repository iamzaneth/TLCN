"""Published CAMS threshold analysis and read-only regulatory source diagnostics."""
from collections import Counter
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from app.api.auth import require_admin, require_expert
from app.repositories.base import DataSourceUnavailable
from app.repositories.live import LiveUnavailable
from app.schemas.exceedances import Analysis, Candidate, ModelCatalog, ModelExceedances, ModelPollutant, RegulatoryAnalysis, RegulatoryBasis, RegulatoryCatalog
from app.services.exceedances.model import MODEL_POLLUTANTS, MODEL_UNIT, summarize_model
from app.services.exceedances.registry import CATALOG, TABLE, Period, Policy, RegulatoryPeriod, RegulatoryPollutant, registry_payload
from app.services.exceedances.regulatory import FIRST_APPLICABLE_DATE, analysis_bounds, summarize_cams, summarize_regulatory
from app.services.temporal import DashboardQuery
from app.services.exceedances.published import read_published

router = APIRouter(tags=['exceedances'], dependencies=[Depends(require_admin)])
shared_router = APIRouter(prefix='/exceedances', tags=['exceedances'], dependencies=[Depends(require_expert)])
model_router = APIRouter(prefix='/exceedances/model', tags=['exceedances'])


@shared_router.get('/qcvn/catalog', response_model=RegulatoryCatalog)
def regulatory_catalog(request: Request, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    try:
        catalog = request.app.state.dashboard_service.get_expert_catalog()
    except DataSourceUnavailable:
        raise HTTPException(503, 'Chưa truy cập được danh mục CAMS đã công bố.') from None
    return RegulatoryCatalog(timeline=catalog['timeline'], start=catalog['start'], end=catalog['end'],
                             locations=catalog['locations'], thresholds=CATALOG,
                             pollutants=[p for p in MODEL_POLLUTANTS if p in catalog['metrics']])


@shared_router.get('/qcvn', response_model=RegulatoryAnalysis)
def regulatory_analysis(
    request: Request, response: Response, start: date, end: date, pollutant: RegulatoryPollutant,
    period: RegulatoryPeriod, timeline_id: Annotated[str, Query(min_length=1, max_length=128)],
    province_code: Annotated[str | None, Query(min_length=1, max_length=32)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    data_basis: RegulatoryBasis = 'cams_assumed',
):
    response.headers['Cache-Control'] = 'no-store'
    if period not in TABLE[pollutant]:
        raise HTTPException(422, 'QCVN chưa quy định giới hạn cho chất và kỳ trung bình đã chọn.')
    if not 0 <= (end - start).days < 366 or start == date.min or end == date.max:
        raise HTTPException(422, 'Chọn khoảng từ 1 đến 366 ngày.')
    if data_basis == 'verified' and start < FIRST_APPLICABLE_DATE:
        raise HTTPException(422, 'Chọn ngày từ 12/09/2023 để đối chiếu quan trắc theo QCVN này.')
    first, last = analysis_bounds(start, end, period)
    service = request.app.state.dashboard_service
    try:
        _, locations = service.get_regulatory_scope(timeline_id)
        names = {area['code']: area['name'] for area in locations}
        if data_basis == 'cams_assumed':
            series = service.get_cams_regulatory_series(first, last, pollutant, timeline_id, province_code)
            return summarize_cams(series, start, end, pollutant, period, names, offset)
        observations = service.get_regulatory_observations(first, last, pollutant, timeline_id, province_code)
        return summarize_regulatory(observations, start, end, pollutant, period, names, offset)
    except DataSourceUnavailable:
        raise HTTPException(503, 'Chưa truy cập được dữ liệu đã công bố cho phạm vi đã chọn.') from None


@model_router.get('/catalog', response_model=ModelCatalog)
def model_catalog(request: Request):
    if request.app.state.dashboard_data_source != 'gold':
        raise HTTPException(503, 'Cần dữ liệu CAMS đã công bố để phân tích.')
    try:
        catalog = request.app.state.dashboard_service.get_expert_catalog()
    except DataSourceUnavailable:
        raise HTTPException(503, 'Chưa truy cập được danh mục CAMS đã công bố.') from None
    thresholds = {}
    for pollutant in MODEL_POLLUTANTS:
        metadata = catalog['metrics'].get(pollutant)
        if metadata and metadata['unit'] == MODEL_UNIT:
            cuts = (metadata.get('mapScale') or {}).get('breakpoints', [])
            thresholds[pollutant] = cuts[0] if cuts else None
    return ModelCatalog(
        start=catalog['start'], end=catalog['end'], timeline=catalog['timeline'],
        locations=catalog['locations'], thresholds=thresholds,
    )


@model_router.get('', response_model=ModelExceedances)
def model_analysis(
    request: Request, response: Response, start: date, end: date, pollutant: ModelPollutant,
    threshold: Annotated[float, Query(gt=0, allow_inf_nan=False)],
    timeline_id: Annotated[str, Query(min_length=1, max_length=128)],
    province_code: Annotated[str | None, Query(min_length=1, max_length=32)] = None,
    offset: Annotated[int, Query(ge=0, le=25000)] = 0,
):
    response.headers['Cache-Control'] = 'no-store'
    if not 0 <= (end - start).days < 366:
        raise HTTPException(422, 'Chọn khoảng tối đa 366 ngày, với ngày kết thúc từ ngày bắt đầu trở đi.')
    if request.app.state.dashboard_data_source != 'gold':
        raise HTTPException(503, 'Cần dữ liệu CAMS đã công bố để phân tích.')
    try:
        samples = request.app.state.dashboard_service.get_model_daily_samples(
            start, end, pollutant, timeline_id, province_code,
        )
    except (ValueError, OverflowError):
        raise HTTPException(422, 'Phạm vi dữ liệu chưa tương thích. Hãy thu hẹp kỳ phân tích.') from None
    except DataSourceUnavailable:
        raise HTTPException(503, 'Chưa truy cập được dữ liệu CAMS cho phạm vi đã chọn.') from None
    return summarize_model(samples, start, end, Decimal(str(threshold)), offset=offset)


@router.get('/standards/catalog')
@shared_router.get('/standards')
def catalog():
    return registry_payload()


@shared_router.get('/summary', response_model=Analysis)
@shared_router.get('/locations', response_model=Analysis)
@shared_router.get('/timeline', response_model=Analysis)
@shared_router.get('/calendar', response_model=Analysis)
@router.get('/admin/exceedances/quality', response_model=Analysis)
def analyze(request: Request, response: Response, start: date, end: date,
            mode: Literal['live', 'historical'] = 'live', period: Period = '24h', policy: Policy = 'retrospective',
            source: Literal['waqi', 'api_ninjas', 'cams'] | None = None,
            pollutant: Literal['pm25', 'pm10', 'so2', 'no2', 'o3', 'co', 'tsp'] | None = None,
            province_code: str | None = None, location_id: str | None = None, timeline_id: str | None = None,
            compatibility_id: str | None = None,
            limit: Annotated[int, Query(ge=1, le=200)] = 50,
            offset: Annotated[int, Query(ge=0, le=100000)] = 0,
            sort: Literal['location', 'pollutant', 'source'] = 'location'):
    response.headers['Cache-Control'] = 'no-store'
    if end < start or (end-start).days > 366:
        raise HTTPException(422, 'Select an ordered range of at most 367 calendar days')
    if policy == 'applicable' and start < date(2023, 9, 12):
        raise HTTPException(422, 'Historical regulations are not verified. Select retrospective comparison.')
    if (mode == 'historical' and source in ('waqi', 'api_ninjas')) or (mode == 'live' and source == 'cams'):
        raise HTTPException(422, 'Source does not belong to the selected data mode')
    candidates = []
    publication = None
    try:
        if mode == 'live':
            live = request.app.state.live_service
            snapshot = live.snapshot()
            for row in live.locations(source=source, province_code=province_code, snapshot=snapshot):
                if location_id and row.id != location_id: continue
                clock = row.observed_at_utc or row.collected_at_utc
                # Current generation only, never pretend to query historical snapshots.
                if clock:
                    from app.services.exceedances.engine import VN
                    if not start <= clock.astimezone(VN).date() <= end: continue
                measurements = {m.pollutant.replace('pm2.5', 'pm25'): m for m in row.measurements}
                for p in ([pollutant] if pollutant else ['pm25', 'pm10', 'so2', 'no2', 'o3', 'co']):
                    m = measurements.get(p)
                    reasons = ['aqi_is_not_concentration'] if row.source == 'waqi' else ['unverified_reference_volume', 'unverified_hourly_mean']
                    if not m or m.concentration_native is None: reasons.append('concentration_unavailable')
                    if row.validation_status not in ('valid', 'partial'): reasons.append('quality_failure')
                    candidates.append(Candidate(location_id=row.id, location_name=row.display_name,
                        province_code=row.province_code, source=row.source, pollutant=p,
                        value=m.concentration_native if m else None, native_unit=m.native_unit if m else None,
                        observed_at=row.observed_at_utc.isoformat() if row.observed_at_utc else None,
                        collected_at=row.collected_at_utc.isoformat() if row.collected_at_utc else None,
                        measurement_type='index' if row.source == 'waqi' else 'unknown', averaging_basis='provider_snapshot', reasons=reasons))
            scope = 'Latest validated Live generation only; date filters do not retrieve past snapshots. Candidate denominator = location × selected pollutant slots, including missing concentrations.'
        else:
            if request.app.state.dashboard_data_source != 'gold':
                raise HTTPException(503, 'Published Gold is required; demo data is not evaluated')
            data = read_published(request.app.state.dashboard_service, DashboardQuery('daily', start.isoformat(), end.isoformat(), source='cams', timeline_id=timeline_id, compatibility_id=compatibility_id))
            meta = data.metadata
            if not meta or not meta.published_timeline_id:
                raise HTTPException(503, 'Published pinned Gold timeline required')
            if meta.source != 'cams' or (timeline_id and meta.published_timeline_id != timeline_id) or (compatibility_id and meta.compatibility_id != compatibility_id):
                raise HTTPException(503, 'Gold publication or compatibility does not match the selected contract')
            publication = meta.published_timeline_id
            names = {p.province_code: p.province_name for p in data.province_snapshots}
            for row in data.dashboard_trend_records:
                if province_code and row.province_code != province_code: continue
                identity = 'cams:' + row.province_code
                if location_id and location_id != identity: continue
                for p in ([pollutant] if pollutant else ['pm25', 'pm10', 'so2', 'no2', 'o3', 'co']):
                    value = getattr(row, p, None)
                    metric = meta.metrics.get(p)
                    reasons = ['unverified_reference_volume', 'native_model_samples_not_validated_interval_means']
                    if value is None: reasons.append('concentration_unavailable')
                    candidates.append(Candidate(location_id=identity, location_name=names.get(row.province_code, row.province_code),
                        province_code=row.province_code, source='cams', pollutant=p, value=value,
                        native_unit=metric.unit if metric else None, observed_at=row.date.isoformat(),
                        measurement_type='modeled', averaging_basis=meta.temporal_aggregation,
                        reasons=reasons, publication_id=publication))
            scope = 'Published Gold daily available-sample diagnostics only; no unpublished tables. Denominator = published province/day × pollutant slots; unpublished days remain unknown, outside this record denominator.'
    except ValueError:
        raise HTTPException(422, 'Gold selection is incompatible or too large; narrow the analysis range or compatibility selection') from None
    except (DataSourceUnavailable, LiveUnavailable):
        raise HTTPException(503, 'Selected analytical source unavailable; no fallback or zero-compliance result') from None
    reasons = Counter(reason for c in candidates for reason in c.reasons)
    candidates.sort(key=lambda c: (getattr(c, {'location': 'location_name', 'pollutant': 'pollutant', 'source': 'source'}[sort]), c.source, c.pollutant, c.observed_at or ''))
    return Analysis(mode=mode, start=start, end=end, period=period, policy=policy, publication_id=publication,
        candidate_count=len(candidates), eligible_percentage=0 if candidates else None,
        candidates=candidates[offset:offset+limit], total=len(candidates), limit=limit, offset=offset,
        reasons=dict(reasons), scope=scope)
