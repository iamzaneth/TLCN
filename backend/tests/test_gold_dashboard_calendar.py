"""Published Gold calendar, source isolation and presentation contracts."""
import unittest
from app.repositories.gold.colors import concentration_metadata
from datetime import date,datetime
import pytest
from app.repositories.gold.calendar import calendar_window,aqi_calendar
from app.repositories.gold.history import VN
from app.repositories.factory import create_dashboard_repository
from app.core.config import Settings
from app.repositories.gold.dashboard import GoldDashboardRepository


def test_runtime_is_gold_only():
    assert isinstance(create_dashboard_repository(Settings()),GoldDashboardRepository)
    with pytest.raises(ValueError):create_dashboard_repository(Settings(dashboard_data_source='parquet'))


def test_calendar_bounds_and_leap_year():
    assert calendar_window(date(2024,2,29))==(date(2023,3,1),date(2024,3,1))
    assert calendar_window(date(2025,12,1))==(date(2025,1,1),date(2026,1,1))


class History:
    def resolve(self,timeline_id):return {'timeline_id':'pinned'}
    def select(self,context,**selection):return ([{'release_id':'real-published'}],None,datetime(2024,3,1,tzinfo=VN),[])
    def air_quality(self,*args,**kwargs):
        assert args[0]=='daily' and args[3]=='pm25'
        assert kwargs['context']['timeline_id']==kwargs['timeline_id']=='pinned'
        assert args[1]==datetime(2023,3,1,tzinfo=VN)
        assert args[2]==datetime(2024,3,1,tzinfo=VN)
        return {'rows':[{'aqi_date_local':'2024-02-29','aqi':0,'aqi_status':'ok','source':'fixture','series_id':'one','published_release_id':'r'}], 'next_cursor':None}


def test_daily_aqi_is_not_recalculated_zero_is_valid():
    result=aqi_calendar(History(),'VN-01')
    assert len(result['rows'])==366
    assert result['valid_days']==1
    assert result['rows'][-1]['aqi']==0
    assert result['rows'][0]['aqi'] is None
    assert result['rows'][-1]['release_id']=='r'


def test_ambiguous_daily_series_rejected():
    class Duplicate(History):
        def air_quality(self,*args,**kwargs):
            r=super().air_quality(*args,**kwargs);r['rows']*=2;return r
    with pytest.raises(ValueError,match='one compatible series'):aqi_calendar(Duplicate(),'VN-01')


@pytest.mark.anyio
async def test_gold_outage_503_no_fallback():
    from app.main import create_app
    from app.repositories.base import DataSourceUnavailable
    from httpx import AsyncClient,ASGITransport
    class Unavailable:
        def get_dashboard(self,query=None):raise DataSourceUnavailable('no publication')
    async with AsyncClient(transport=ASGITransport(app=create_app(Settings(),Unavailable())),base_url='http://test') as c:
        for path in ['/api/dashboard','/api/admin/dashboard']:
            response=await c.get(path)
            assert response.status_code==503
            assert 'Gold' in response.json()['detail']


def test_environmental_requires_manifest_snapshot():
    from app.repositories.gold.serving import GoldServingRepository
    from app.repositories.base import DataSourceUnavailable
    class Client:
        def query(self,sql):
            return [dict(release_id='r',output_snapshots_json='{"dim_location":123}',scope_start_utc='2025-01-01T00:00:00Z',scope_end_utc='2025-01-02T00:00:00Z')]
    s=GoldServingRepository(Client())
    with pytest.raises(DataSourceUnavailable,match='manifest'):s.environmental('01','r',datetime.fromisoformat('2025-01-01T01:00:00+00:00'))
    with pytest.raises(ValueError,match='outside pinned'):s.environmental('01','r',datetime.fromisoformat('2025-02-01T00:00:00+00:00'))


class ColorTests(unittest.TestCase):
    def test_six_fixed_unit_specific_scales(self):
        first=concentration_metadata('hourly_native_samples')
        self.assertEqual(len(first),6)
        self.assertNotEqual(first['co'].map_scale.breakpoints,first['pm25'].map_scale.breakpoints)
        for metadata in first.values():
            self.assertEqual(metadata.unit,'µg/m³')
            self.assertEqual(metadata.map_scale.version,'analytical-concentration-colors-v1')
            self.assertEqual(metadata.map_scale.sample_count,0) # fixed domains, not quantile estimates
            self.assertEqual(len(metadata.map_scale.breakpoints),3)
        self.assertEqual(first['pm25'].map_scale.breakpoints,concentration_metadata('daily_available_sample_mean')['pm25'].map_scale.breakpoints)
