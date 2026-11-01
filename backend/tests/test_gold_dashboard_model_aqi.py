"""Dashboard uses model facts from the same publication as concentrations."""
from copy import deepcopy
import json
import pytest
from app.repositories.gold.model_aqi import enrich_dashboard, METHOD
from app.repositories.gold.history import GoldHistoryRepository
from app.repositories.gold.serving import GoldServingRepository
from app.repositories.base import DataSourceUnavailable
from test_gold_projection import S


class Client:
    def __init__(self, facts):
        self.facts = facts
        self.sql = []
    def query(self, sql):
        self.sql.append(sql)
        return deepcopy(self.facts)


def setup(resolution='daily', aqi=175):
    segment = deepcopy(S)
    segment['snapshots']['fact_model_aqi_' + resolution] = 987
    timecol = 'aqi_date_local' if resolution == 'daily' else 'hour_start_utc'
    at = '2026-01-01' if resolution == 'daily' else '2026-01-01T03:00:00Z'
    fact = dict(release_id='r', series_id='s', **{timecol: at}, aqi=aqi,
                category='unhealthy', status='valid' if aqi is not None else 'not_calculable',
                missing_reason=None if aqi is not None else 'missing_input',
                aqi_origin='model_estimated', method_version=METHOD,
                metadata_json=json.dumps({'dominant_pollutants':['pm25']}))
    rows = [dict(release_id=release, series_id=series, source=source, **{timecol:at},
                 pollutant=pollutant, value=12.5, aqi=None, applicability_profile='area_estimate')
            for release, series, source in [('r','s','cams'),('old','s','cams'),('r','other','cams'),('r','s','waqi')]
            for pollutant in ['pm25','pm10']]
    client = Client([fact])
    history = GoldHistoryRepository(GoldServingRepository(client))
    context = dict(timeline_id='pinned', segments=[segment])
    return history, context, rows


@pytest.mark.parametrize('resolution', ['hourly','daily'])
@pytest.mark.parametrize('aqi', [175, 0, None])
def test_exact_publication_identity_and_missing_values(resolution, aqi):
    history, context, rows = setup(resolution, aqi)
    enrich_dashboard(history, context, resolution, S['start'], S['end'], {}, rows)
    for row in rows[:2]:
        assert row['aqi'] == aqi
        assert row['aqi_origin'] == 'model_estimated'
        assert row['aqi_method_version'] == METHOD
        assert row['dominant_pollutants'] == ['pm25']
        assert row['value'] == 12.5 and row['applicability_profile'] == 'area_estimate'
    assert all(row['aqi'] is None for row in rows[2:])
    sql = history.client.sql[0]
    assert 'FOR VERSION AS OF 987' in sql
    assert "release_id='r'" in sql and METHOD in sql
    assert 'gold_current_release' not in sql
    assert 'gold_timeline_current' not in sql


def test_missing_fact_or_monthly_keeps_aqi_missing():
    for monthly in (True, False):
        history, context, rows = setup()
        if not monthly:
            context['segments'][0]['snapshots'].pop('fact_model_aqi_daily')
        enrich_dashboard(history, context, 'monthly' if monthly else 'daily', S['start'], S['end'], {}, rows)
        assert not history.client.sql
        assert all(row['aqi'] is None for row in rows)


def test_duplicate_model_fact_is_rejected():
    history, context, rows = setup()
    history.client.facts *= 2
    with pytest.raises(DataSourceUnavailable, match='Duplicate'):
        enrich_dashboard(history, context, 'daily', S['start'], S['end'], {}, rows)


def test_distribution_counts_materialized_model_categories_once():
    from unittest.mock import patch
    history, _, _ = setup()
    result = dict(published_timeline_id='pinned', missing_scopes=[], rows=[
        dict(series_id='s', category='unhealthy'), dict(series_id='s', category=None),
        dict(series_id='s', category='good')])
    with patch('app.repositories.gold.model_aqi.read', return_value=result) as read:
        distribution = history.aqi_distribution(start=S['start'], end=S['end'],
            admin_code='01', timeline_id='pinned', compatibility_id='lane', method_version=METHOD)
    assert distribution['counts'] == {'unhealthy':1, 'unavailable':1, 'good':1}
    assert distribution['series_days'] == 3
    assert distribution['published_timeline_id'] == 'pinned'
    assert read.call_args.args[1:] == ('daily', S['start'], S['end'], '01', 'pinned', 25000, 'lane', METHOD)
