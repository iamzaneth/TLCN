"""Assertions recovered from retired readers on the canonical publication API."""
import base64,json,re
from datetime import date
from unittest.mock import Mock
import pytest
from app.repositories.base import DataSourceUnavailable
from app.repositories.history import HistoryRepository,SILVER,GOLD
from app.repositories.history_presentation import HistoryPresentation


def fixture():
    client=Mock();pins={**{'nessie.aq_silver.'+n:i+1 for i,n in enumerate(sorted(SILVER))},**{'nessie.aq_gold.'+n:i+100 for i,n in enumerate(sorted(GOLD))}}
    record=dict(publication_id='fixed-publication',snapshots_json=json.dumps(pins),validation_json='{}')
    return HistoryRepository(client),client,record


def test_bounded_pages_keep_publication_and_visit_each_materialized_row_once():
    repo,client,record=fixture();data=[dict(series_id='s',value=float(i),period_start=f'2025-01-{i%28+1:02}') for i in range(1200)]
    def query(sql):
        if 'aq_gold.current' in sql or 'aq_gold.publication WHERE' in sql:return [record]
        offset=int(re.search(r'OFFSET (\d+)',sql).group(1));limit=int(re.search(r'LIMIT (\d+)',sql).group(1))
        return [dict(row) for row in data[offset:offset+limit]]
    client.query.side_effect=query;cursor=None;seen=[];pages=0
    while True:
        page=repo.history(limit=37,cursor=cursor,source_system='cams');seen.extend(r['value'] for r in page['rows']);pages+=1
        assert len(page['rows'])<=37 and page['publication_id']=='fixed-publication'
        cursor=page['next_cursor']
        if not cursor:break
        assert pages<40
    assert seen==list(map(float,range(1200))) and len(seen)==len(set(seen))
    assert sum('aq_gold.current' in call.args[0] for call in client.query.call_args_list)==1
    assert max(call.args[0].count('FOR VERSION AS OF') for call in client.query.call_args_list)<=5


def test_materialized_month_pages_never_reaverage_or_scan_daily_rows():
    repo,client,record=fixture()
    client.query.side_effect=lambda sql:[record] if 'aq_gold.current' in sql else []
    repo.history(granularity='monthly',start='2024-01-01',end='2025-01-01',source_system='cams')
    sql=client.query.call_args.args[0]
    assert 'fact_aqi_period FOR VERSION AS OF' in sql and "period_grain='monthly'" in sql
    assert 'sum_daily_aqi' in sql and 'valid_days' in sql and 'expected_days' in sql
    assert 'avg(' not in sql.lower() and 'fact_aqi_daily' not in sql


def test_all_measurement_products_pin_units_and_source_filters_without_fallback():
    repo,client,record=fixture();client.query.side_effect=lambda sql:[record] if 'aq_gold.current' in sql else []
    repo.history(metric='pm25',source_system='cams',method_version='method',province_id='01')
    sql=client.query.call_args.args[0]
    for name in ('fact_pollutant_measurement','fact_environmental_measurement','fact_pollutant_iaqi'):
        assert name+' FOR VERSION AS OF' in sql
    assert sql.count("unit_verification_status='verified_source_contract'")==3
    assert "s.source_system='cams'" in sql and "s.method_version='method'" in sql and "l.province_id='01'" in sql
    assert 'stg_metric_period' not in sql and 'aq_silver.observation' not in sql
    client.query.side_effect=DataSourceUnavailable('offline')
    with pytest.raises(DataSourceUnavailable):repo.history(metric='pm25')


def test_calendar_preserves_zero_null_leap_day_and_stored_daily_aqi():
    presentation=HistoryPresentation(Mock());presentation.history=Mock()
    presentation.history.resolve.return_value={'publication_id':'pinned'}
    presentation.history.history.return_value=dict(rows=[dict(period_start='2024-12-31',value=0.,quality_status='valid',source_system='cams',series_id='s',method_version='method',aqi_origin='model_estimated')])
    calendar=presentation.calendar('01',months=12,end=date(2024,12,31))
    assert len(calendar['rows'])==366 and calendar['valid_days']==1
    assert calendar['rows'][-1]['aqi']==0. and calendar['rows'][0]['aqi'] is None
    assert calendar['rows'][-1]['release_id']=='pinned'
    assert presentation.history.history.call_args.kwargs['publication_id']=='pinned'
    assert any(r['date']=='2024-02-29' for r in calendar['rows'])
    presentation.history.history.return_value['rows']*=2
    with pytest.raises(ValueError,match='compatible series'):presentation.calendar('01',months=12,end=date(2024,12,31))


def test_category_and_quality_are_server_aggregates_with_unknowns_preserved():
    repo,client,record=fixture()
    unknown=dict(valid_hours=None,expected_hours=None,coverage_ratio=None)
    client.query.side_effect=lambda sql:[record] if 'aq_gold.current' in sql else [dict(unknown)]
    quality=repo.quality()
    assert quality['rows']==[unknown]
    sql=client.query.call_args.args[0]
    assert 'GROUP BY' in sql and 'sum(f.valid_observations)' in sql and 'count_if(f.is_eligible)' in sql
    assert 'coalesce' not in sql.lower()
    repo.categories();sql=client.query.call_args.args[0]
    assert 'GROUP BY' in sql and "json_extract_scalar(f.lineage_json,'$.category')" in sql
    assert 'CASE' not in sql and 'count(*) days' in sql


def test_invalid_cursor_does_not_reach_a_publication_or_data_query():
    repo,client,_=fixture()
    for cursor in ('not-json',base64.urlsafe_b64encode(b'{"offset":-1}').decode()):
        with pytest.raises(ValueError):repo.history(cursor=cursor)
    assert client.query.call_count==0


def test_quality_preserves_unknown_collection_and_uses_vietnam_date_boundaries():
    repo,client,record=fixture();presentation=HistoryPresentation(client)
    unknown=dict(collection_attempts=None,failed_ingestions=None,absent_slots=None,invalid_measurements=2,missing_value_slots=3)
    client.query.side_effect=lambda sql:[record] if 'aq_gold.current' in sql else [dict(unknown)]
    result=presentation.quality(source='waqi',start='2024-02-29',end='2024-03-01')
    assert result['rows']==[unknown]
    sql=client.query.call_args.args[0]
    assert "AT TIME ZONE 'Asia/Ho_Chi_Minh'" in sql
    assert "'conflict'" in sql and '0 invalid_measurements' not in sql
    assert 'cast(NULL AS BIGINT) collection_attempts' in sql and 'cast(NULL AS BIGINT) failed_ingestions' in sql


def test_quality_reason_dictionary_is_not_a_numeric_analytics_metric():
    from app.services.analytics import AnalyticsQuery
    with pytest.raises(ValueError,match='Unknown metric'):AnalyticsQuery(metric='metricQualityReasons')


def test_explicit_model_method_and_null_values_never_borrow_another_method():
    presentation=HistoryPresentation(Mock());presentation.history=Mock()
    presentation.history.resolve.return_value={'publication_id':'pinned'}
    source=dict(series_id='s',period_start='2024-02-29',value=None,source_system='cams',province_id='01',method_version='selected-method',aqi_origin='model_estimated',applicability_profile='cams-profile')
    presentation.history.history.return_value=dict(rows=[dict(source)],next_cursor=None)
    result=presentation.read(resolution='daily',pollutant='aqi',source='cams',method_version='selected-method')
    assert result['rows'][0]['aqi'] is None and result['rows'][0]['aqi_method_version']=='selected-method'
    assert result['rows'][0]['aqi_origin']=='model_estimated' and result['published_timeline_id']=='pinned'
    assert all(call.kwargs['method_version']=='selected-method' for call in presentation.history.history.call_args_list)
    presentation.history.history.return_value=dict(rows=[],next_cursor=None)
    assert presentation.read(resolution='daily',pollutant='aqi',source='cams',method_version='absent-method')['rows']==[]
    assert all(call.kwargs.get('method_version')!='reference' for call in presentation.history.history.call_args_list)


def test_source_reporting_identity_remains_available_after_all_values_withdrawn():
    repo,client,record=fixture()
    descriptor=dict(series_id='s',dataset_id='waqi/live',source_system='waqi',location_id='station',method_version='native')
    client.query.side_effect=lambda sql:[record] if 'aq_gold.current' in sql else [descriptor] if sql.startswith('SELECT s.*') else []
    assert repo.catalog()['series']==[descriptor]
    assert repo.history(source_system='waqi',method_version='native')['rows']==[]
    assert "s.source_system='waqi'" in client.query.call_args.args[0] and "s.method_version='native'" in client.query.call_args.args[0]


def test_calendar_timestamp_bounds_are_rejected_before_query_even_outside_available_history():
    repo,client,_=fixture()
    for granularity in ('daily','monthly','yearly'):
        with pytest.raises(ValueError,match='local midnight'):
            repo.history(granularity=granularity,start='2020-01-01T00:00:00Z',end='2020-01-02T00:00:00Z')
    assert client.query.call_count==0
    presentation=HistoryPresentation(client)
    with pytest.raises(ValueError,match='local midnight'):
        presentation.read(resolution='daily',start='2020-01-01T00:00:00Z',end='2020-01-02T00:00:00Z')
    assert client.query.call_count==0


def test_ninjas_calendar_overlapping_points_are_missing_until_series_selected():
    p=HistoryPresentation(Mock());p.history=Mock();p.history.resolve.return_value={'publication_id':'p'}
    rows=[dict(series_id=s,period_start='2026-11-05',value=v,quality_status='valid',source_system='api_ninjas',method_version='provider',aqi_origin='provider') for s,v in [('a',10.),('b',90.)]]
    p.history.history.return_value=dict(rows=rows)
    result=p.calendar('56',1,date(2026,11,30),source='api_ninjas')
    overlap=next(r for r in result['rows'] if r['date']=='2026-11-05')
    assert overlap['aqi'] is None and overlap['sampling_point_series_ids']==['a','b']
    assert overlap['quality_status']=='ambiguous_sampling_points'
    p.history.history.return_value=dict(rows=rows[:1])
    selected=p.calendar('56',1,date(2026,11,30),source='api_ninjas',series_id='a')
    assert next(r for r in selected['rows'] if r['date']=='2026-11-05')['aqi']==10.
