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


def environmental_history(rows, snapshots=None, source='cams', catalog=None):
    from app.repositories.gold.history import GoldHistoryRepository
    from app.repositories.gold.serving import GoldServingRepository
    class Client:
        def __init__(self): self.sql=[]
        def query(self, sql):
            self.sql.append(sql)
            if sql.startswith('SELECT location_id,admin_code,name'):
                return [dict(location_id='vn-01',admin_code='01',name='Hà Nội')]
            if sql.startswith('SELECT e.metric,e.unit,e.physical_quantity'):
                return catalog or []
            return rows
    client=Client()
    history=GoldHistoryRepository(GoldServingRepository(client))
    segment=dict(release_id='published-cams',start='2025-01-01T17:00:00Z',end='2025-01-03T17:00:00Z',
                 compatibility_id='lane',method_version='model-v2',
                 snapshots=snapshots if snapshots is not None else {'fact_environmental_hourly':101,'mart_environmental_daily':102,'dim_location':103},
                 series=[dict(series_id='cams-series',source_system=source,applicability_profile='area_estimate')])
    context=dict(timeline_id='pinned',segments=[segment])
    return history,context,client


def environmental_row(at='2025-01-01T17:00:00Z', value=-3, count=1, total=None):
    return dict(admin_code='01',environmental_time=at,dataset_count=1,
                r_t2m=1,u_t2m='degC',q_t2m='temperature',v_t2m=value,n_t2m=count,s_t2m=value*count if total is None else total)


def test_environmental_dashboard_preserves_signed_values_units_scope_and_snapshot_pins():
    from app.repositories.gold.dashboard_environmental import read_environmental
    from app.repositories.gold.serving import instant
    row=environmental_row()
    row.update(r_co_column=1,u_co_column='mg/m2',q_co_column='column_mass',v_co_column=120,n_co_column=1,s_co_column=120)
    history,context,client=environmental_history([row])
    points,metadata=read_environmental(history,context,'hourly',instant(context['segments'][0]['start']),instant(context['segments'][0]['end']),{'source':'cams'})
    assert points[('01',instant(row['environmental_time']))]=={'t2m':(-3,1),'co_column':(120,1)}
    assert metadata['t2m'].unit=='°C'
    assert metadata['coColumn'].unit=='mg/m²'
    assert metadata['coColumn'].quantity=='column_mass'
    assert len(client.sql)==1
    assert 'FOR VERSION AS OF 101' in client.sql[0] and 'FOR VERSION AS OF 103' in client.sql[0]
    assert "e.release_id='published-cams'" in client.sql[0]
    assert "e.hour_start_utc>=TIMESTAMP '2025-01-01 17:00:00" in client.sql[0]
    assert "e.hour_start_utc<TIMESTAMP '2025-01-03 17:00:00" in client.sql[0]


def test_environmental_monthly_uses_real_sample_sums_not_a_mean_of_daily_means():
    from app.repositories.gold.dashboard_environmental import read_environmental
    from app.repositories.gold.serving import instant
    history,context,client=environmental_history([environmental_row('2025-01-02',10,1),environmental_row('2025-01-03',20,3)])
    points,_=read_environmental(history,context,'monthly',instant(context['segments'][0]['start']),instant(context['segments'][0]['end']),{})
    assert points[('01',date(2025,1,1))]['t2m']==(17.5,4)
    assert 'mart_environmental_daily FOR VERSION AS OF 102' in client.sql[0]
    assert 'avg(' not in client.sql[0].lower()


@pytest.mark.parametrize('change',[{'dataset_count':2},{'r_t2m':2},{'u_t2m':'K'},{'q_t2m':'column_mass'},{'v_t2m':float('inf')}])
def test_environmental_dashboard_rejects_ambiguous_or_unverified_values(change):
    from app.repositories.gold.dashboard_environmental import read_environmental
    from app.repositories.gold.serving import instant
    from app.repositories.base import DataSourceUnavailable
    history,context,_=environmental_history([{**environmental_row(),**change}])
    with pytest.raises(DataSourceUnavailable):
        read_environmental(history,context,'hourly',instant(context['segments'][0]['start']),instant(context['segments'][0]['end']),{})


def test_missing_environmental_snapshot_or_non_cams_source_never_borrows_data():
    from app.repositories.gold.dashboard_environmental import read_environmental
    from app.repositories.gold.serving import instant
    for snapshots,source in [({'dim_location':103},'cams'),(None,'waqi')]:
        history,context,client=environmental_history([environmental_row()],snapshots,source)
        assert read_environmental(history,context,'hourly',instant(context['segments'][0]['start']),instant(context['segments'][0]['end']),{})==({},{})
        assert client.sql==[]


def test_environmental_dashboard_merges_into_both_dto_shapes_without_changing_aqi():
    from unittest.mock import patch
    from app.services.temporal import DashboardQuery
    history,context,_=environmental_history([environmental_row()])
    rows=[dict(admin_code='01',location_id='vn-01',series_id='cams-series',source='cams',pollutant=p,unit='ug/m3',value=10,
               hour_start_utc='2025-01-01T17:00:00Z',observation_time='2025-01-01T17:00:00Z',
               source_resolution_minutes=60,temporal_support='instantaneous',spatial_representation='area_estimate',
               applicability_profile='area_estimate',aqi_method_version='model-v2',aqi=42,aqi_category='good',
               quality_status='ok',coverage=1) for p in ('pm25','pm10','co','no2','so2','o3')]
    history.resolve=lambda timeline_id:context
    repository=GoldDashboardRepository(history.serving)
    query=DashboardQuery('hourly',start='2025-01-01T17:00',end='2025-01-01T17:00')
    with patch('app.repositories.gold.dashboard.GoldHistoryRepository',return_value=history), \
         patch('app.repositories.gold.dashboard_history.read_dashboard_history',return_value={'rows':rows,'published_release_ids':['published-cams'],'missing_scopes':[]}), \
         patch('app.repositories.gold.model_aqi.enrich_dashboard'):
        for read in (repository.get_dashboard,repository.get_admin_dashboard):
            result=read(query)
            assert result.province_snapshots[0].aqi==42
            assert result.province_snapshots[0].t2m==-3
            assert result.dashboard_trend_records[0].t2m==-3
            assert result.dashboard_trend_records[0].metric_sample_counts['t2m']==1
            assert result.metadata.metrics['t2m'].unit=='°C'
            assert result.metadata.published_timeline_id=='pinned'
            wire=result.model_dump(mode='json',by_alias=True)
            assert wire['provinceSnapshots'][0]['t2m']==-3
            assert wire['metadata']['metrics']['t2m']['unit']=='°C'

        from app.repositories.base import DataSourceUnavailable
        with patch('app.repositories.gold.dashboard.read_environmental',side_effect=DataSourceUnavailable('auxiliary source unavailable')):
            for read in (repository.get_dashboard,repository.get_admin_dashboard):
                result=read(query)
                assert result.province_snapshots[0].aqi==42
                assert result.province_snapshots[0].t2m is None
                assert 't2m' not in result.metadata.metrics
                assert result.metadata.environmental_status=='unavailable'
                assert 'Không tải được dữ liệu tổng cột/khí tượng' in result.metadata.environmental_note


def test_environmental_catalog_keeps_groups_available_across_query_gaps_without_borrowing_values():
    from unittest.mock import patch
    from app.services.temporal import DashboardQuery
    catalog=[dict(metric='co_column',unit='mg/m2',physical_quantity='column_mass',valid_values=12,dataset_count=1),
             dict(metric='t2m',unit='degC',physical_quantity='temperature',valid_values=12,dataset_count=1)]
    history,context,client=environmental_history([],catalog=catalog)
    history.resolve=lambda timeline_id:context
    rows=[dict(admin_code='01',location_id='vn-01',series_id='cams-series',source='cams',pollutant='pm25',unit='ug/m3',value=10,
               hour_start_utc='2025-01-02T18:00:00Z',observation_time='2025-01-02T18:00:00Z',
               source_resolution_minutes=60,temporal_support='instantaneous',spatial_representation='area_estimate',
               applicability_profile='area_estimate',aqi_method_version='model-v2',aqi=42,aqi_category='good',quality_status='ok',coverage=1)]
    repository=GoldDashboardRepository(history.serving)
    query=DashboardQuery('hourly',start='2025-01-02T18:00',end='2025-01-02T18:00')
    with patch('app.repositories.gold.dashboard.GoldHistoryRepository',return_value=history), \
         patch('app.repositories.gold.dashboard_history.read_dashboard_history',return_value={'rows':rows,'published_release_ids':['published-cams'],'missing_scopes':[]}), \
         patch('app.repositories.gold.model_aqi.enrich_dashboard'):
        for read in (repository.get_dashboard,repository.get_admin_dashboard):
            result=read(query)
            assert result.metadata.environmental_status=='empty'
            assert result.model_dump(mode='json',by_alias=True,exclude_unset=True)['metadata']['environmentalStatus']=='empty'
            assert result.metadata.metrics['coColumn'].unit=='mg/m²'
            assert result.metadata.metrics['t2m'].unit=='°C'
            assert result.province_snapshots[0].t2m is None
            assert result.dashboard_trend_records[0].t2m is None
            assert result.province_snapshots[0].aqi==42
    discovery=[sql for sql in client.sql if sql.startswith('SELECT e.metric,e.unit,e.physical_quantity')]
    assert len(discovery)==2
    assert all('FOR VERSION AS OF 101' in sql and 'FOR VERSION AS OF 103' in sql for sql in discovery)
    assert all("e.release_id='published-cams'" in sql for sql in discovery)
    assert all("e.hour_start_utc>=TIMESTAMP '2025-01-01 17:00:00" in sql for sql in discovery)


def test_environmental_catalog_does_not_claim_unpublished_tables_or_invalid_units():
    from app.repositories.gold.dashboard_environmental import read_environmental_catalog
    from app.repositories.gold.serving import instant
    from app.repositories.base import DataSourceUnavailable
    history,context,client=environmental_history([],snapshots={'dim_location':103})
    lo,hi=(instant(context['segments'][0][key]) for key in ('start','end'))
    assert read_environmental_catalog(history,context,lo,hi,{})==({},'not_published')
    assert client.sql==[]
    history,context,client=environmental_history([],catalog=[dict(metric='t2m',unit='K',physical_quantity='temperature',valid_values=12,dataset_count=1)])
    with pytest.raises(DataSourceUnavailable,match='catalog units'):
        read_environmental_catalog(history,context,lo,hi,{})
