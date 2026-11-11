import unittest
import pytest
from datetime import date,datetime,timezone
from unittest.mock import Mock,patch
from fastapi.testclient import TestClient
from app.core.config import Settings
from app.main import create_app
from app.repositories.base import DataSourceUnavailable
from app.repositories.sql import literal,ident,instant
from app.repositories.calendar import calendar_window
from app.repositories.gold.colors import concentration_metadata
from app.repositories.priorities import who_level

@pytest.mark.parametrize('value,expected', [(5, 'AQG'), (5.001, 'IT-4'), (10, 'IT-4'), (15, 'IT-3'), (25, 'IT-2'), (35, 'IT-1'), (35.001, 'above-IT-1')])
def test_who_boundaries(value, expected):
    assert who_level(value) == expected

def test_endpoint_requires_admin_dependency():
    from app.api.routes.dashboard import router
    from app.api.auth import require_admin
    route = next((r for r in router.routes if r.path == '/admin/priorities'))
    assert any((d.call is require_admin for d in route.dependant.dependencies))


def annual_fixture(rows):
    from app.repositories.priorities import priorities
    history=Mock();history.resolve.return_value={'publication_id':'pinned'}
    history.pinned.side_effect=lambda c,name:'pinned_'+name
    history.client.query.side_effect=lambda sql: ([dict(admin_code=c,admin_name=c) for c in 'abcde'] if 'pinned_dim_admin_unit' in sql else rows)
    return history,priorities


def sample(code,value,valid=8760,expected=8760,year=2025,unit='ug/m3',series=None):
    return dict(province_id=code,name=code,series_id=series or code,year=year,value=value,unit=unit,valid_samples=valid,expected_samples=expected)


def test_canonical_complete_samples_competition_ties_partial_and_missing():
    history,priorities=annual_fixture([sample('a',20.),sample('b',20.),sample('c',10.),sample('d',50.,valid=2000)])
    result=priorities(history,2025);rows={r['province_code']:r for r in result['rows']}
    assert [rows[x]['rank'] for x in 'abc']==[1,1,3]
    assert rows['a']['annual_pm25']==20. and rows['a']['coverage']==1.
    assert rows['d']['annual_pm25']==50. and rows['d']['rank'] is None and rows['d']['who_level'] is None
    assert rows['e']['annual_pm25'] is None and rows['e']['rank'] is None
    assert result['timeline_id']=='pinned' and result['year']==2025
    assert 'FOR VERSION' not in result['aggregation_method']
    assert history.pinned.call_args_list[0].args[1]=='fact_pollutant_measurement'


def test_canonical_annual_mixed_lanes_and_invalid_sample_support_rejected():
    history,priorities=annual_fixture([sample('a',11.),sample('a',11.,series='other')])
    with pytest.raises(ValueError,match='compatible'):priorities(history,2025)
    for row in [sample('a',11.,expected=0,valid=0),sample('a',11.,valid=9000),sample('a',11.,unit='unknown'),sample('a',float('nan'))]:
        history,priorities=annual_fixture([row]);result=priorities(history,2025)['rows'][0]
        assert not result['eligible'] and result['rank'] is None and result['who_level'] is None


def test_canonical_future_year_is_never_ranked_and_leap_denominator_is_preserved():
    history,priorities=annual_fixture([sample('a',11.,year=2099)])
    with pytest.raises(DataSourceUnavailable):priorities(history,2099)
    history,priorities=annual_fixture([sample('a',11.,year=2024,valid=8784,expected=8784)])
    result=priorities(history,2024)['rows'][0]
    assert result['eligible'] and result['expected_samples']==8784 and result['rank']==1


def test_withdrawn_or_missing_annual_measurements_keep_province_unranked():
    history,priorities=annual_fixture([sample('a',None,valid=0),sample('b',11.)])
    rows={r['province_code']:r for r in priorities(history,2025)['rows']}
    assert rows['a']['rank'] is None and rows['a']['annual_pm25'] is None and not rows['a']['eligible']
    assert rows['a']['who_level'] is None and 'no_data' in rows['a']['reasons']
    assert rows['c']['rank'] is None and rows['c']['annual_pm25'] is None
    assert rows['b']['rank']==1
