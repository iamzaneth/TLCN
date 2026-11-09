"""Explicit synthetic non-production interval fixtures."""
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.services.exceedances.registry import threshold, CATALOG
from app.services.exceedances.engine import Observation, VN, aggregate, episodes, normalized, eligibility
from app.api.routes.exceedances import router

START = datetime(2026, 1, 1, tzinfo=VN)


def series(n=24, value='51', pollutant='pm25', **kw):
    return [Observation(location_id='test-only', location_name='Synthetic fixture', source='test', pollutant=pollutant,
        start=START+timedelta(hours=i), end=START+timedelta(hours=i+1), value=Decimal(value),
        unit='µg/Nm³', basis='qcvn_standard', measurement_type='measured', averaging_basis='validated_1h_mean', **kw) for i in range(n)]


@pytest.mark.parametrize('day,policy,limit', [(date(2025,12,31),'applicable',50), (date(2026,1,1),'applicable',45), (date(2003,1,1),'applicable',None), (date(2003,1,1),'retrospective',50), (date(2023,9,11),'applicable',None), (date(2023,9,12),'applicable',50)])
def test_dated_registry(day,policy,limit):
    rule=threshold('pm25','24h',day,policy)
    assert (rule.limit if rule else None)==limit


def test_catalog_exact_and_unsupported():
    assert len(CATALOG)==18
    assert threshold('so2','1h',START.date()).limit==350
    assert threshold('co','8h',START.date()).limit==10000
    assert threshold('co2','1h',START.date()) is None
    assert threshold('pm25','1h',START.date()) is None


@pytest.mark.parametrize('value,exceeded', [('45',False),('45.0000000001',True),('44.9999999999',False)])
def test_strict_precision(value,exceeded):
    w=aggregate(series(value=value),'24h',START,START+timedelta(days=1))[0]
    assert w.exceeded is exceeded
    assert w.amount >= 0 and w.percentage >= 0
    assert w.ratio==Decimal(value)/45


def test_conversion_requires_independently_verified_inputs():
    o=series(1)[0].model_copy(update=dict(unit='µg/m³',basis='actual',conversion_verified=True,temperature_k=Decimal('298.15'),pressure_pa=Decimal(101325)))
    assert normalized(o)==51
    for changes in [dict(pressure_pa=None),dict(temperature_k=None),dict(conversion_verified=False),dict(basis='unknown'),dict(unit='ppm')]:
        with pytest.raises(ValueError): normalized(o.model_copy(update=changes))


def test_sources_fail_closed():
    o=series(1)[0]
    assert 'aqi_is_not_concentration' in eligibility(o.model_copy(update=dict(source='waqi')))
    assert 'unverified_hourly_mean' in eligibility(o.model_copy(update=dict(source='api_ninjas', averaging_basis='snapshot')))
    assert 'unpublished_or_unpinned_gold' in eligibility(o.model_copy(update=dict(source='cams',measurement_type='modeled')))
    assert 'interpolated_not_independent' in eligibility(o.model_copy(update=dict(interpolated=True)))
    assert 'unverified_reference_volume' in eligibility(o.model_copy(update=dict(unit='µg/m³',basis='unknown')))


def test_model_stays_indicative():
    data=[o.model_copy(update=dict(source='cams',measurement_type='modeled',published=True,publication_id='synthetic-published-fixture')) for o in series()]
    assert aggregate(data,'24h',START,START+timedelta(days=1))[0].status=='INDICATIVE'


def test_missing_duplicates_order_and_local_day():
    data=series()
    w=aggregate(list(reversed(data)),'24h',START.astimezone(timezone.utc),(START+timedelta(days=1)).astimezone(timezone.utc))[0]
    assert w.exceeded and w.valid_inputs==24
    for inputs in [data[:10]+data[11:],data+[data[0]]]:
        w=aggregate(inputs,'24h',START,START+timedelta(days=1))[0]
        assert w.exceeded is None and w.status=='NOT_EVALUABLE'
    with pytest.raises(ValueError): aggregate(data,'24h',START+timedelta(hours=1),START+timedelta(days=2))


def test_hourly_events_split_on_missing_and_stale():
    data=series(4,value='351',pollutant='so2')
    windows=aggregate([data[0],data[2],data[3]],'1h',START,START+timedelta(hours=4))
    events=episodes(windows,START+timedelta(hours=4))
    assert [e['observed_hours'] for e in events]==[1,2]
    assert events[1]['start']==START+timedelta(hours=2)
    assert events[1]['end_state']=='ongoing'
    assert episodes(windows,START+timedelta(days=2))[-1]['end_state']=='unknown'
    assert aggregate(series(1,value='350',pollutant='so2'),'1h',START,START+timedelta(hours=1))[0].exceeded is False


def test_overlapping_eight_hours_are_not_duration():
    windows=aggregate(series(10,value='10001',pollutant='co'),'8h',START,START+timedelta(hours=10))
    assert len(windows)==3 and all(w.exceeded for w in windows)
    assert all(e['observed_hours'] is None for e in episodes(windows,START+timedelta(hours=10)))


def test_daily_streak_not_hourly_exposure():
    windows=aggregate(series(48),'24h',START,START+timedelta(days=2))
    event=episodes(windows,START+timedelta(days=3))[0]
    assert event['exceeding_days']==2 and event['observed_hours'] is None


def test_leap_year_and_annual_completeness():
    begin=datetime(2024,1,1,tzinfo=VN)
    data=[o.model_copy(update=dict(start=begin+timedelta(hours=i),end=begin+timedelta(hours=i+1))) for i,o in enumerate(series(366*24))]
    windows=aggregate(data,'annual',begin,datetime(2025,1,1,tzinfo=VN))
    assert windows[0].valid_inputs==8784 and windows[0].exceeded
    assert aggregate(data[:-1],'annual',begin,datetime(2025,1,1,tzinfo=VN))[0].exceeded is None
    leap=aggregate(data,'24h',datetime(2024,2,29,tzinfo=VN),datetime(2024,3,1,tzinfo=VN))[0]
    assert leap.valid_inputs==24


def test_api_no_demo_fallback_and_policy_validation():
    app=FastAPI(); app.include_router(router,prefix='/api')
    from app.api.auth import require_admin
    app.dependency_overrides[require_admin] = lambda: {'role': 'admin'}
    app.state.dashboard_data_source='demo'
    client=TestClient(app)
    assert client.get('/api/standards/catalog').status_code==200
    for params in ['mode=historical&start=2026-01-01&end=2026-01-02','policy=applicable&start=2003-01-01&end=2003-01-02','start=2020-01-01&end=2026-01-01']:
        r=client.get('/api/exceedances/summary?'+params)
        assert r.status_code in (422,503)


def test_gold_only_calls_bounded_published_dashboard():
    from app.schemas.dashboard import DashboardData,DashboardMetadata,DashboardTrendRecord,MetricMetadata
    calls=[]
    data=DashboardData(province_snapshots=[],emission_records=[],emission_sectors=[],dashboard_trend_records=[DashboardTrendRecord(province_code='01',date=date(2026,1,1),pm25=60,pm10=None,o3=None,no2=None,so2=None,co=None)],metadata=DashboardMetadata(source='cams',generation='published-test',start='2026-01-01',end='2026-01-01',snapshot_date=None,metrics={'pm25':MetricMetadata(unit='µg/m³',quantity='concentration')},temporal_aggregation='daily_available_sample_mean',timezone='Asia/Ho_Chi_Minh',minimum_spatial_coverage=None,minimum_monthly_coverage=None,note='fixture',published_timeline_id='published-test'))
    def read(query): calls.append(query); return data
    app=FastAPI();app.include_router(router,prefix='/api');app.state.dashboard_data_source='gold';app.state.dashboard_service=SimpleNamespace(get_dashboard=read)
    from app.api.auth import require_admin
    app.dependency_overrides[require_admin] = lambda: {'role': 'admin'}
    response=TestClient(app).get('/api/exceedances/summary?mode=historical&start=2026-01-01&end=2026-01-01&pollutant=pm25')
    assert response.status_code==200, response.text
    body=response.json()
    assert body['candidate_count']==1 and body['exceeding_windows'] is None
    assert body['candidates'][0]['measurement_type']=='modeled'
    assert calls[0].start=='2026-01-01' and calls[0].resolution=='daily'


def test_partial_hour_bounds_are_not_validated_hours():
    with pytest.raises(ValueError, match='whole-hour'):
        aggregate(series(2,pollutant='so2'),'1h',START+timedelta(minutes=30),START+timedelta(hours=2))


def test_pinned_cache_never_reuses_latest_or_other_publication():
    from app.services.exceedances.published import read_published
    from app.services.temporal import DashboardQuery
    class Service:
        def __init__(self): self.calls=0
        def get_dashboard(self,q):
            self.calls+=1
            return SimpleNamespace(metadata=SimpleNamespace(published_timeline_id=q.timeline_id))
    service=Service()
    for timeline in ['a','a','b',None,None]:
        read_published(service,DashboardQuery('daily','2026-01-01','2026-01-02',timeline_id=timeline))
    assert service.calls==4


@pytest.mark.parametrize('role', ['user', 'expert'])
def test_exceedances_reject_non_admin(role):
    from app.api.auth import current_profile
    app = FastAPI()
    app.include_router(router, prefix='/api')
    app.dependency_overrides[current_profile] = lambda: {'role': role}
    client = TestClient(app)
    for path in ['standards/catalog', 'exceedances/summary', 'exceedances/locations', 'exceedances/timeline', 'exceedances/calendar', 'admin/exceedances/quality']:
        assert client.get('/api/' + path + '?start=2026-01-01&end=2026-01-02').status_code == 403
