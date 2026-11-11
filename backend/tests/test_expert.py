from datetime import date
from types import SimpleNamespace
import pytest
from pydantic import ValidationError
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api.routes.expert import router
from app.api.auth import current_profile
from app.api.dependencies import get_dashboard_service
from app.schemas.dashboard import DashboardData, DashboardMetadata, DashboardTrendRecord, ProvinceSnapshot, MetricMetadata
from app.services.expert import ExpertQuery, analyze, quantile


def sample():
    rows=[]
    for y in (2024,2025):
        for m in range(1,13):
            for code in ('a','b'):
                value=float(m+(y-2024)*10) if code=='a' else None
                if y==2024 and m==2: continue  # Entire missing month must remain in the denominator.
                rows.append(DashboardTrendRecord(province_code=code,date=date(y,m,1),pm25=value,pm10=None,o3=None,no2=None,so2=None,co=None,t2m=value*2 if value is not None else None))
    return DashboardData(province_snapshots=[ProvinceSnapshot(province_code=c,province_name=c,aqi=None,status=None,pm25=None,pm10=None) for c in ('a','b')],dashboard_trend_records=rows,emission_records=[],emission_sectors=[],metadata=DashboardMetadata(source='cams',generation='g1',published_timeline_id='t1',start='2024-01-01',end='2025-12-31',snapshot_date=None,metrics={'pm25':MetricMetadata(unit='µg/m³',quantity='concentration'),'t2m':MetricMetadata(unit='°C',quantity='temperature')},temporal_aggregation='monthly',timezone='Asia/Ho_Chi_Minh',minimum_spatial_coverage=None,minimum_monthly_coverage=None,note='fixture'))


def query(**kw):
    return ExpertQuery(**(dict(locations=['a','b'],metrics=['pm25','t2m'],start='2024-01-01',end='2025-12-31',comparison_year=2025,timeline_id='t1')|kw))


def test_missing_month_quantiles_and_rolling():
    result=analyze(sample(),query())
    s=result['series'][0]
    assert s['statistics']['expected']==24
    assert s['statistics']['n']==23
    assert s['points'][1]['value'] is None
    assert s['points'][2]['rolling'] is None
    assert s['points'][4]['rolling']==4
    assert quantile([0,10,20,30],.25)==7.5
    missing=result['series'][2]
    assert missing['statistics']['mean'] is None and not missing['eligible']
    assert missing['comparison']['delta'] is None


def test_paired_correlation_and_constant_series():
    result=analyze(sample(),query())
    pair=result['correlations'][0]
    assert pair['n']==23 and pair['pearson']==pytest.approx(1) and pair['spearman']==pytest.approx(1)
    data=sample()
    for row in data.dashboard_trend_records: row.t2m=5
    pair=analyze(data,query())['correlations'][0]
    assert pair['pearson'] is None and pair['spearman'] is None and pair['reason']


def test_comparison_and_zero_base():
    data=sample()
    for row in data.dashboard_trend_records:
        if row.date.year==2024: row.pm25=0
    c=analyze(data,query())['series'][0]['comparison']
    assert c['eligible'] and c['delta']==16.5 and c['percent'] is None
    assert analyze(sample(),query(min_coverage=1))['series'][0]['comparison']['delta'] is None


def test_unknown_metric_and_unpinned_source():
    with pytest.raises(ValueError): analyze(sample(),query(metrics=['unknown_metric']))
    with pytest.raises(ValueError): analyze(sample(),query(timeline_id='changed'))
    with pytest.raises(ValidationError): query(start='2024-01-02')
    with pytest.raises(ValidationError): query(end='2025-12-20')
    with pytest.raises(ValidationError): query(locations=['a','a'])


def client(role=None, source='gold'):
    app=FastAPI()
    app.include_router(router,prefix='/api')
    app.state.dashboard_data_source=source
    app.dependency_overrides[get_dashboard_service]=lambda:SimpleNamespace(get_dashboard=lambda q:sample())
    if role: app.dependency_overrides[current_profile]=lambda:dict(id='user',role=role,is_active=True)
    return TestClient(app)


@pytest.mark.parametrize('path,method',[('/catalog','get'),('/analysis','post')])
def test_route_authorization(path,method):
    kwargs={'json':query().model_dump(mode='json')} if method=='post' else {}
    assert getattr(client(),method)('/api/expert'+path,**kwargs).status_code==401
    assert getattr(client('user'),method)('/api/expert'+path,**kwargs).status_code==403
    for role in ('expert','admin'):
        assert getattr(client(role),method)('/api/expert'+path,**kwargs).status_code==200
    assert getattr(client('expert','demo'),method)('/api/expert'+path,**kwargs).status_code==503


def test_timezone_month_boundary():
    from datetime import datetime, timezone
    data=sample()
    data.dashboard_trend_records=[DashboardTrendRecord(province_code='a',date=datetime(2024,12,31,17,tzinfo=timezone.utc),pm25=42,pm10=None,o3=None,no2=None,so2=None,co=None)]
    s=analyze(data,query())['series'][0]
    assert s['points'][12]['date']=='2025-01' and s['points'][12]['value']==42
    assert s['points'][11]['value'] is None


def test_aqi_monthly_statistics_and_annual_daily_weight():
    data = sample()
    for row in data.dashboard_trend_records:
        row.aqi = row.pm25
        row.metric_sample_counts = {'aqi': 31 if row.date.month == 1 else 1}
    result = analyze(data, query(locations=['a'], metrics=['aqi']))
    series = result['series'][0]
    assert series['unit'] == 'AQI'
    assert series['points'][1]['value'] is None
    assert series['annual'][1]['mean'] == pytest.approx((31*11+sum(range(12,23)))/42)
    assert series['annual'][1]['valid_days'] == 42
    assert series['annual'][1]['sum_daily_aqi'] == 528
    assert series['annual'][0]['n'] == 11
    assert series['annual'][0]['expected'] == 12
    assert series['comparison']['b']['mean'] == pytest.approx(528/42)
    assert result['metadata']['metrics']['aqi']['quantity'] == 'index'


def test_aqi_zero_and_all_missing():
    data = sample()
    for row in data.dashboard_trend_records:
        row.aqi = 0 if row.province_code == 'a' else None
    result = analyze(data, query(metrics=['aqi']))
    assert result['series'][0]['annual'][0]['mean'] == 0
    assert result['series'][1]['statistics']['mean'] is None
    assert result['series'][1]['annual'][0]['mean'] is None
    assert not result['series'][1]['annual'][0]['eligible']


def test_aqi_catalog_and_analysis_endpoints():
    with client('expert') as c:
        catalog = c.get('/api/expert/catalog').json()
        assert catalog['metrics']['aqi']['unit'] == 'AQI'
        response = c.post('/api/expert/analysis', json=query(metrics=['aqi']).model_dump(mode='json'))
        assert response.status_code == 200
        assert response.json()['series'][0]['statistics']['mean'] is None


def test_aqi_rolling_correlation_and_partial_year_statistics():
    data = sample()
    for row in data.dashboard_trend_records:
        row.aqi = row.pm25
    result = analyze(data, query(locations=['a'], metrics=['aqi', 't2m'], start='2024-03-01'))
    aqi = result['series'][0]
    assert aqi['points'][2]['rolling'] == 4
    assert aqi['annual'][0]['expected'] == 10
    assert aqi['annual'][0]['n'] == 10
    assert aqi['annual'][0]['mean'] == 7.5
    assert result['correlations'][0]['pearson'] == pytest.approx(1)
    assert result['correlations'][0]['spearman'] == pytest.approx(1)
