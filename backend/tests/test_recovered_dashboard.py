"""Canonical dashboard value, unit, time, pin and ambiguity regression fixtures."""
import json
from unittest.mock import Mock
import pytest
from app.repositories.dashboard import DashboardRepository
from app.repositories.history import SILVER,GOLD
from app.repositories.base import DataSourceUnavailable
from app.services.temporal import DashboardQuery


def fixture(resolution='daily'):
    pins={**{'nessie.aq_silver.'+n:i+1 for i,n in enumerate(sorted(SILVER))},**{'nessie.aq_gold.'+n:i+100 for i,n in enumerate(sorted(GOLD))}}
    context=dict(publication_id='exact-publication',snapshots_json=json.dumps(pins))
    hourly=resolution=='hourly';at='2025-01-01T17:00:00+00:00' if hourly else '2025-01-02'
    fact=dict(series_id='lane',period_start=at,value=42.,source_system='cams',province_id='01',name='Province',
        location_id='01',method_version='method',aqi_origin='model_estimated',quality_status='valid',coverage_ratio=1.,valid_days=1)
    measure=dict(province_id='01',name='Province',series_id='lane',period_start_utc='2025-01-01T17:00:00+00:00',
        metric_values={'t2m':-3.,'co_column':120.,'pm25':0.},metric_units={'t2m':'degC','co_column':'mg/m2','pm25':'ug/m3'},metric_counts={'t2m':1,'co_column':1,'pm25':1})
    client=Mock()
    def query(sql):
        if 'aq_gold.current' in sql or 'aq_gold.publication WHERE' in sql:return [context]
        if 'SELECT min(f.' in sql:return [dict(lo=at,hi=at)]
        if 'map_agg' in sql:return [measure]
        return [fact]
    client.query.side_effect=query
    return DashboardRepository(client),client,context,fact,measure


def test_signed_environmental_values_units_counts_and_aqi_survive_both_dtos():
    for resolution in ('hourly','daily'):
        repo,client,context,fact,measure=fixture(resolution)
        result=repo.get_dashboard(DashboardQuery(resolution,start='2025-01-02',end='2025-01-02'))
        point=result.dashboard_trend_records[0];snapshot=result.province_snapshots[0]
        assert point.aqi==snapshot.aqi==42. and point.t2m==snapshot.t2m==-3.
        assert point.co_column==120. and point.pm25==0.
        assert point.metric_sample_counts['t2m']==1
        assert result.metadata.metrics['t2m'].unit=='°C' and result.metadata.metrics['coColumn'].unit=='mg/m²'
        assert result.metadata.published_timeline_id=='exact-publication'
        wire=result.model_dump(mode='json',by_alias=True)
        assert wire['provinceSnapshots'][0]['t2m']==-3. and wire['metadata']['metrics']['t2m']['unit']=='°C'
        sql=client.query.call_args.args[0]
        assert 'fact_environmental_measurement FOR VERSION AS OF' in sql
        assert 'dim_series FOR VERSION AS OF' in sql and "s.source_system='cams'" in sql
        assert 'stg_metric_period' not in sql and 'avg(' not in sql.lower()
        assert sql.count("unit_verification_status='verified_source_contract'")==3


def test_ambiguous_daily_series_and_missing_pins_fail_closed():
    repo,client,context,fact,_=fixture();query=client.query.side_effect
    client.query.side_effect=lambda sql:[fact,dict(fact,series_id='second')] if sql.startswith('SELECT s.series_id') else query(sql)
    with pytest.raises(DataSourceUnavailable,match='one source/method'):repo.get_dashboard(DashboardQuery('daily'))
    context['snapshots_json']='{}'
    with pytest.raises(DataSourceUnavailable,match='manifest'):repo.get_dashboard(DashboardQuery('daily'))
    client.query.side_effect=DataSourceUnavailable('offline')
    with pytest.raises(DataSourceUnavailable):repo.get_dashboard(DashboardQuery('daily'))


def test_dashboard_return_values_do_not_mutate_subsequent_results():
    repo,_,_,_,_=fixture()
    first=repo.get_dashboard(DashboardQuery('daily'));first.dashboard_trend_records[0].metric_sample_counts['t2m']=999
    first.dashboard_trend_records[0].pm25=-1
    second=repo.get_dashboard(DashboardQuery('daily'))
    assert second.dashboard_trend_records[0].metric_sample_counts['t2m']==1 and second.dashboard_trend_records[0].pm25==0.


def hourly_fixture():
    from datetime import datetime,timedelta,timezone
    repo,client,context,fact,measure=fixture('hourly');at=datetime(2025,1,1,tzinfo=timezone.utc)
    facts=[dict(fact,period_start=(at+timedelta(hours=i)).isoformat(),value=None) for i in range(24)]
    measurements=[dict(measure,period_start_utc=(at+timedelta(hours=i)).isoformat(),metric_values={'pm25':float(i)},metric_units={'pm25':'ug/m3'},metric_counts={'pm25':1}) for i in range(24)]
    def query(sql):
        if 'aq_gold.current' in sql or 'aq_gold.publication WHERE' in sql:return [context]
        if sql.startswith('SELECT min('):return [dict(lo=facts[0]['period_start'],hi=facts[-1]['period_start'])]
        import re
        from datetime import datetime
        rows=measurements if 'map_agg' in sql else facts
        selected=[]
        for row in rows:
            clock=datetime.fromisoformat(row['period_start_utc'] if 'map_agg' in sql else row['period_start'])
            bounds=re.findall(r"f\.(?:hour_start_utc|period_start_utc)(>=|<)TIMESTAMP '([^']+)'",sql)
            if all((clock>=datetime.fromisoformat(value.replace(' UTC','+00:00')) if op=='>=' else clock<datetime.fromisoformat(value.replace(' UTC','+00:00'))) for op,value in bounds):selected.append(row)
        return selected
    client.query.side_effect=query
    return repo


def test_hourly_values_are_source_instants_and_three_hour_view_is_decimated():
    repo=hourly_fixture()
    data=repo.get_dashboard(DashboardQuery('hourly'))
    assert len(data.dashboard_trend_records)==24
    assert [r.pm25 for r in data.dashboard_trend_records]==list(map(float,range(24)))
    assert all(r.aqi is None for r in data.dashboard_trend_records)
    decimated=repo.get_dashboard(DashboardQuery('3h'))
    assert [r.pm25 for r in decimated.dashboard_trend_records]==list(map(float,range(0,24,3)))
    assert decimated.metadata.cadence_hours==3


def test_public_and_admin_hourly_api_bounds_and_midnight_keep_utc_instants():
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.core.config import Settings
    from app.api.auth import current_profile
    app=create_app(Settings(),hourly_fixture())
    app.dependency_overrides[current_profile]=lambda:dict(id='test-admin',role='admin',is_active=True)
    with TestClient(app) as client:
        for endpoint in ('/api/dashboard','/api/admin/dashboard'):
            response=client.get(endpoint,params=dict(resolution='hourly',start='2025-01-01T01:00:00Z',end='2025-01-01T05:00:00Z'))
            assert response.status_code==200,response.text
            rows=response.json()['dashboardTrendRecords']
            assert len(rows)==5 and rows[0]['date']=='2025-01-01T01:00:00Z' and rows[-1]['pm25']==5.
        midnight=client.get('/api/dashboard',params=dict(resolution='hourly',start='2025-01-01T00:00:00Z',end='2025-01-01T00:00:00Z'))
        assert midnight.status_code==200 and midnight.json()['dashboardTrendRecords'][0]['date']=='2025-01-01T00:00:00Z'
        assert client.get('/api/dashboard',params=dict(resolution='hourly',start='2025-01-01',end='2025-03-01')).status_code==422
        equivalent=client.get('/api/dashboard',params=dict(resolution='hourly',start='2025-01-01T08:00:00+07:00',end='2025-01-01T12:00:00+07:00'))
        assert [r['pm25'] for r in equivalent.json()['dashboardTrendRecords']]==list(map(float,range(1,6)))


def test_published_environmental_catalog_survives_query_gap_without_values():
    repo,client,context,fact,measure=fixture();query=client.query.side_effect
    def gap(sql):
        if 'SELECT metric_code,canonical_unit' in sql:return [dict(metric_code='t2m',canonical_unit='degC'),dict(metric_code='co_column',canonical_unit='mg/m2')]
        if 'map_agg' in sql:return []
        return query(sql)
    client.query.side_effect=gap
    result=repo.get_dashboard(DashboardQuery('daily'))
    assert result.metadata.environmental_status=='empty'
    assert result.metadata.metrics['t2m'].unit=='°C' and result.metadata.metrics['coColumn'].unit=='mg/m²'
    assert result.province_snapshots[0].t2m is None and result.province_snapshots[0].aqi==42.
    assert result.dashboard_trend_records[0].t2m is None
    assert any('dim_metric FOR VERSION AS OF' in c.args[0] for c in client.query.call_args_list)
    client.query.side_effect=lambda sql:[dict(metric_code='t2m',canonical_unit=None)] if 'SELECT metric_code,canonical_unit' in sql else gap(sql)
    with pytest.raises(DataSourceUnavailable,match='unit'):repo.get_dashboard(DashboardQuery('daily'))


def test_all_six_pollutants_share_one_bounded_projection():
    repo,client,_,_,measure=fixture();codes=['pm25','pm10','o3','no2','so2','co']
    measure.update(metric_values={metric:float(i) for i,metric in enumerate(codes)},metric_units={metric:'ug/m3' for metric in codes},metric_counts={metric:1 for metric in codes})
    result=repo.get_dashboard(DashboardQuery('daily'))
    assert [getattr(result.dashboard_trend_records[0],metric) for metric in codes]==list(map(float,range(6)))
    projections=[call.args[0] for call in client.query.call_args_list if 'map_agg' in call.args[0]]
    assert len(projections)==1 and 'LIMIT 25001' in projections[0]
    assert 'SELECT *' not in projections[0] and "pollutant='" not in projections[0]


def test_admin_annual_projection_weights_actual_sample_counts():
    from datetime import datetime,timezone
    from app.schemas.dashboard import DashboardTrendRecord
    from app.services.admin_projection import project_admin_dashboard
    data=hourly_fixture().get_dashboard(DashboardQuery('hourly'))
    data.metadata.temporal_aggregation='monthly_mean'
    data.dashboard_trend_records=[DashboardTrendRecord(province_code='01',date=datetime(2025,month,1,tzinfo=timezone.utc).date(),pm25=100. if month==1 else 0.,pm10=None,o3=None,no2=None,so2=None,co=None,metric_sample_counts={'pm25':744 if month==1 else 672}) for month in range(1,13)]
    annual=project_admin_dashboard(data).annual_province_summaries
    assert len(annual)==1 and annual[0].pm25_average==pytest.approx(100*744/(744+11*672))


def test_hourly_analytics_uses_bounded_canonical_values():
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.core.config import Settings
    app=create_app(Settings(),hourly_fixture())
    with TestClient(app) as client:
        response=client.get('/api/dashboard/analytics',params=dict(resolution='hourly',start='2025-01-01T01:00:00Z',end='2025-01-01T05:00:00Z'))
        assert response.status_code==200,response.text
        body=response.json()
        assert body['summary']['validCount']==5 and body['summary']['mean']==3.
        assert len(body['timeline'])==5
        assert client.get('/api/dashboard',params=dict(resolution='hourly',start='2025-01-01',end='2025-03-01')).status_code==422


def test_ninjas_overlapping_points_return_explicit_missingness_without_aggregation():
    repo,client,context,fact,measure=fixture();query=client.query.side_effect
    first=dict(fact,source_system='api_ninjas',aqi_origin='provider',spatial_representation='city_proxy')
    second=dict(first,series_id='point-b',location_id='point-b',value=90.)
    client.query.side_effect=lambda sql:[first,second] if sql.startswith('SELECT s.series_id') else [] if 'map_agg' in sql else query(sql)
    result=repo.get_dashboard(DashboardQuery('daily',source='api_ninjas'))
    assert result.province_snapshots[0].aqi is None
    assert result.province_snapshots[0].quality_status=='ambiguous_sampling_points'
    assert result.dashboard_trend_records[0].aqi is None
    assert result.dashboard_trend_records[0].metric_quality_reasons['aqi']=='multiple_provider_sampling_points_select_series'
    assert result.metadata.missing_scopes[0]['series_ids']==['lane','point-b']
    assert len(result.metadata.source_provenance)==2
    assert all('avg(' not in call.args[0].lower() for call in client.query.call_args_list)
