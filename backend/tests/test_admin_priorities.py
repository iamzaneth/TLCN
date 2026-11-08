from datetime import datetime, timezone
from types import SimpleNamespace
import pytest
from app.repositories.gold.priorities import _annual, who_level

@pytest.mark.parametrize('value,expected', [(5,'AQG'), (5.001,'IT-4'), (10,'IT-4'), (15,'IT-3'), (25,'IT-2'), (35,'IT-1'), (35.001,'above-IT-1')])
def test_who_boundaries(value, expected):
    assert who_level(value) == expected

def sample(code, value, valid=2920, cadence=180, series=None, unit='ug/m3'):
    return dict(admin_code=code, series_id=series or code, unit=unit, source_resolution_minutes=cadence,
                temporal_support='instantaneous', spatial_representation='area_estimate', valid_samples=valid,
                distinct_samples=valid, off_grid=0, value_sum=value * valid if valid else None)

class History:
    def __init__(self, rows, missing=None):
        self.client = SimpleNamespace(query=lambda sql: rows)
        self.missing = missing or []
        self.bounds = None
    def select(self, context, **kwargs):
        self.bounds = kwargs
        return ([{'start':'2025-01-01','withdrawn':False}], kwargs['start'], kwargs['end'], self.missing)
    def sql(self, *args, **kwargs):
        return 'SELECT * FROM published_hourly'

def test_complete_native_samples_are_ranked_and_ties_use_competition_rank():
    history = History([sample('a', 20), sample('b', 20), sample('c', 10), sample('d', 50, valid=2000)])
    result, _ = _annual(history, {}, 2025, {'a':'A','b':'B','c':'C','d':'D','e':'E'}, 'lane')
    rows = {r['province_code']:r for r in result}
    assert [rows[x]['rank'] for x in 'abc'] == [1,1,3]
    assert rows['a']['annual_pm25'] == 20 and rows['a']['coverage'] == 1
    assert rows['d']['rank'] is None and rows['d']['who_level'] is None and rows['d']['annual_pm25'] == 50
    assert rows['e']['annual_pm25'] is None and rows['e']['rank'] is None
    assert history.bounds['start'] == datetime(2024,12,31,17,tzinfo=timezone.utc)
    assert history.bounds['end'] == datetime(2025,12,31,17,tzinfo=timezone.utc)

def test_hourly_and_mixed_contracts_and_missing_scope():
    row = sample('a', 11, valid=8760, cadence=60)
    result, _ = _annual(History([row]), {}, 2025, {'a':'A'}, 'lane')
    assert result[0]['eligible'] and result[0]['expected_samples'] == 8760
    result, _ = _annual(History([row, sample('a', 11)]), {}, 2025, {'a':'A'}, 'lane')
    assert not result[0]['eligible'] and 'incompatible_series_or_method' in result[0]['reasons']
    result, _ = _annual(History([row], [{'reason':'withdrawn_scope'}]), {}, 2025, {'a':'A'}, 'lane')
    assert not result[0]['eligible'] and 'unpublished_or_withdrawn_scope' in result[0]['reasons']

def test_future_year_is_never_ranked():
    result, _ = _annual(History([sample('a', 11)]), {}, 2099, {'a':'A'}, 'lane')
    assert not result[0]['eligible'] and 'year_incomplete' in result[0]['reasons']

def test_endpoint_requires_admin_dependency():
    from app.api.routes.dashboard import router
    from app.api.auth import require_admin
    route = next(r for r in router.routes if r.path == '/admin/priorities')
    assert any(d.call is require_admin for d in route.dependant.dependencies)

def test_priorities_returns_published_provinces_and_independent_year():
    from unittest.mock import patch
    from app.repositories.gold.priorities import priorities
    seg = dict(start='2024-12-31T17:00:00Z', end='2025-12-31T17:00:00Z', release_id='r',
               compatibility_id='lane', method_version='v1', snapshots={'mart_air_quality_hourly':1, 'dim_location':2},
               series=[dict(source_system='cams', applicability_profile='area_estimate', series_id='x')])
    history = History([sample('01', 23)])
    history.resolve = lambda **kwargs: {'timeline_id':'t', 'segments':[seg]}
    history.client.query = lambda sql: ([dict(admin_code=f'{i:02}', name=f'Tỉnh {i}') for i in range(1,35)] if 'dim_location' in sql else [sample('01', 23)])
    serving = SimpleNamespace(table=lambda name, release: name, release_filter=lambda release: 'TRUE')
    with patch('app.repositories.gold.priorities.GoldHistoryRepository', return_value=history):
        response = priorities(serving, 2025)
    assert len(response['rows']) == 34
    assert response['rows'][0]['rank'] == 1
    assert response['year'] == 2025 and response['timeline_id'] == 't'
    assert history.bounds['end'] == datetime(2025,12,31,17,tzinfo=timezone.utc)

