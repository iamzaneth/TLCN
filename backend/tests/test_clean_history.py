import base64
import json
from unittest.mock import Mock
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.core.config import Settings
from app.repositories.history import HistoryRepository,SILVER,GOLD
from app.repositories.base import DataSourceUnavailable


def fixture():
    pins={**{'nessie.aq_silver.'+k:i+10 for i,k in enumerate(sorted(SILVER))},**{'nessie.aq_gold.'+k:i+100 for i,k in enumerate(sorted(GOLD))}}
    client=Mock();context={'publication_id':'pub','snapshots_json':json.dumps(pins)}
    def query(sql):
        if 'aq_gold.current' in sql or 'aq_gold.publication' in sql:return [context]
        if ' JOIN ' in sql:return [dict(series_id='s',value=80.5,source_system='waqi',unit='AQI',quality_status='partial')]
        return []
    client.query.side_effect=query
    return HistoryRepository(client),client,context


def test_exact_publication_pins_all_products():
    repo,client,_=fixture()
    result=repo.history(granularity='yearly',source_system='waqi')
    assert result['rows'][0]['value']==80.5
    sql=client.query.call_args.args[0]
    assert 'aqi_period FOR VERSION AS OF' in sql and 'series FOR VERSION AS OF' in sql and 'location FOR VERSION AS OF' in sql
    assert "period_grain='yearly'" in sql
    assert 'avg(' not in sql and 'gold_release' not in sql and 'gold_timeline' not in sql


def test_incomplete_snapshot_manifest_fails_without_fallback():
    repo,_,context=fixture();context['snapshots_json']='{}'
    with pytest.raises(DataSourceUnavailable):repo.history()


def test_current_source_readiness_uses_both_specific_scopes_without_rewriting_provenance():
    repo,_,context=fixture()
    prefix='providers:2026-11-05/2026-11-06:'
    inputs={prefix+'all':dict(source_availability=dict(source='all',status='available',verified_runs=134)),
            prefix+'waqi':dict(source_availability=dict(source='waqi',status='available',verified_runs=62)),
            prefix+'api_ninjas':dict(source_availability=dict(source='api_ninjas',status='no_finalized_runs'))}
    context['inputs_json']=json.dumps(inputs)
    resolved=repo.resolve()
    assert {r['source']:r['status'] for r in resolved['source_availability']}=={'waqi':'available','api_ninjas':'no_finalized_runs'}
    assert json.loads(resolved['inputs_json'])==inputs
    del inputs[prefix+'waqi'];context['inputs_json']=json.dumps(inputs)
    assert any(r['source']=='all' for r in repo.resolve()['source_availability'])


def test_cursor_pins_old_publication_and_rejects_changed_filter():
    repo,client,context=fixture();base=client.query.side_effect
    def query(sql):
        if 'aq_gold.current' in sql or 'aq_gold.publication' in sql:return base(sql)
        if ' JOIN ' in sql:return [{'series_id':'s','value':80.5},{'series_id':'t','value':None}]
        return base(sql)
    client.query.side_effect=query
    first=repo.history(limit=1);assert first['next_cursor']
    repo.history(limit=1,cursor=first['next_cursor'])
    assert any("aq_gold.publication WHERE publication_id='pub'" in call.args[0] for call in client.query.call_args_list)
    with pytest.raises(ValueError):repo.history(limit=1,cursor=first['next_cursor'],source_system='cams')


def test_api_uses_clean_contract_directly_without_feature_flag():
    app=create_app(Settings());repo,client,_=fixture();app.state.gold_repository.client=client
    with TestClient(app) as c:
        response=c.get('/api/history/series?granularity=daily&source_system=waqi')
        assert response.status_code==200,response.text
        assert response.json()['publication_id']=='pub' and response.json()['rows'][0]['value']==80.5
        assert c.get('/api/history/series?start=2024-03-01&end=2024-02-01').status_code==422
        assert c.get('/api/history/series?limit=0').status_code==422


def test_emissions_never_combine_levels():
    repo,client,_=fixture();repo.emissions(aggregation_level='totals')
    assert "aggregation_level='totals'" in client.query.call_args.args[0]
    with pytest.raises(ValueError):repo.emissions(aggregation_level='all')


def test_failed_registered_stage_is_not_readable_by_explicit_id():
    repo,_,context=fixture();context['validation_json']=json.dumps({'_activation_eligible':False})
    with pytest.raises(DataSourceUnavailable):repo.history(publication_id='failed-stage')


def test_daily_category_statistics_use_stored_source_categories_only():
    repo,client,_=fixture();repo.categories()
    sql=client.query.call_args.args[0]
    assert "json_extract_scalar(f.lineage_json,'$.category')" in sql
    assert 'aqi_daily FOR VERSION AS OF' in sql and 'is_eligible' in sql
    assert 'CASE' not in sql and 'aqi_period' not in sql

def test_hour_filters_keep_offset_and_minutes():
    repo,client,_=fixture()
    repo.history(granularity='hourly',start='2026-11-05T00:30:00+07:00',end='2026-11-05T01:30:00+07:00')
    sql=client.query.call_args.args[0]
    assert "2026-11-04 17:30:00 UTC" in sql and "2026-11-04 18:30:00 UTC" in sql

def test_active_pointer_registry_must_also_be_eligible():
    repo,client,context=fixture();context['validation_json']=json.dumps({'_activation_eligible':False})
    with pytest.raises(DataSourceUnavailable):repo.history()
    assert 'JOIN iceberg.aq_gold.publication' in client.query.call_args.args[0]

def test_provider_missing_component_never_uses_overall_as_iaqi():
    from app.repositories.history_presentation import HistoryPresentation
    p=HistoryPresentation(Mock());p.history=Mock();p.history.resolve.return_value={'publication_id':'p'}
    overall=dict(series_id='s',period_start='2026-11-05',value=80.5,source_system='api_ninjas',aqi_origin='provider',method_version='m')
    p.history.history.side_effect=[{'rows':[],'next_cursor':None},{'rows':[overall],'next_cursor':None}]
    result=p.read(resolution='daily',provider=True,source='api_ninjas',pollutant='pm25')
    assert result['rows'][0]['provider_aqi']==80.5
    assert result['rows'][0]['sub_index'] is None and result['rows'][0]['value'] is None
    assert p.history.history.call_args_list[0].kwargs['dataset_ids']==['waqi/live','api_ninjas/province_air_quality']

def test_restored_administrative_endpoints_keep_authorization():
    app=create_app(Settings())
    with TestClient(app) as c:
        for path in ['/api/gold/admin/summary','/api/gold/native/emissions','/api/admin/priorities']:
            assert c.get(path).status_code==401

def test_provider_scheduled_slot_does_not_invent_actual_observation_time():
    from app.repositories.history_presentation import HistoryPresentation
    p=HistoryPresentation(Mock());p.history=Mock();p.history.resolve.return_value={'publication_id':'p'}
    point=dict(series_id='s',period_start='2026-11-04T17:00:00+00:00',value=80.5,source_system='api_ninjas',aqi_origin='provider',method_version='m',observed_at_utc=None)
    p.history.history.return_value={'rows':[point],'next_cursor':None}
    result=p.read(resolution='hourly',provider=True,source='api_ninjas',pollutant='aqi')
    assert result['rows'][0]['observation_time'] is None
    assert result['rows'][0]['hour_start_utc']==point['period_start']
    point=dict(point,source_system='waqi',observed_at_utc='2026-11-04T17:23:00+00:00')
    p.history.history.return_value={'rows':[point],'next_cursor':None}
    assert p.read(resolution='hourly',provider=True,pollutant='aqi')['rows'][0]['observation_time']==point['observed_at_utc']

def test_history_timestamp_filters_never_use_machine_timezone():
    repo,_,_=fixture()
    with pytest.raises(ValueError,match='UTC offset'):
        repo.history(granularity='hourly',start='2026-11-05T00:30:00')


@pytest.mark.parametrize('path', ['/api/history/catalog','/api/history/series','/api/history/quality','/api/history/geography'])
def test_first_run_empty_registry_returns_controlled_unavailable(path):
    app=create_app(Settings())
    client=Mock();client.query.return_value=[]
    app.state.gold_repository.client=client
    with TestClient(app) as api:
        response=api.get(path)
        assert response.status_code==503
        assert 'publication' in response.json()['detail']
    assert len(client.query.call_args_list)==1
    assert 'iceberg.aq_gold.current' in client.query.call_args.args[0]


@pytest.mark.parametrize('records,code', [([], 'history_not_initialized'),
    ([{},{}], 'history_publication_ambiguous'),
    ([{'snapshots_json':'{}'}], 'history_publication_invalid')])
def test_history_readiness_states_have_stable_error_codes(records,code):
    app=create_app(Settings());client=Mock();client.query.return_value=records
    app.state.gold_repository.client=client
    with TestClient(app) as api:
        response=api.get('/api/history/catalog')
        assert response.status_code==503
        assert response.json()['code']==code
        assert response.headers['Cache-Control']=='no-store'


def test_history_transport_failure_retains_service_unavailable_code():
    app=create_app(Settings());client=Mock()
    client.query.side_effect=DataSourceUnavailable('Offline')
    app.state.gold_repository.client=client
    with TestClient(app) as api:
        response=api.get('/api/history/catalog')
        assert response.status_code==503
        assert response.json()['code']=='history_service_unavailable'


def test_timestamp_order_compares_instants_across_offsets():
    repo,client,_=fixture()
    repo.history(granularity='hourly',start='2026-01-01T10:00:00+07:00',end='2026-01-01T04:00:00Z')
    sql=client.query.call_args.args[0]
    assert "2026-01-01 03:00:00 UTC" in sql and "2026-01-01 04:00:00 UTC" in sql
    with pytest.raises(ValueError,match='End must follow'):
        repo.history(granularity='hourly',start='2026-01-01T04:00:00Z',end='2026-01-01T10:00:00+07:00')
