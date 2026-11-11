"""Execute the actual release row builder without a Spark service."""
import copy,unittest
from datetime import date
from aqi.engine import local_day_bounds,HOUR
from aqi.model import DERIVATION,METHOD,method_policy
from model_aqi import materialize_model

class Build:
    start,end=local_day_bounds(date(2024,2,29))
    release_id='new-release'
    contract_hash='new-contract'
    inputs={'nessie.silver.cams_cube_standard':123}
    contract=dict(estimated_hourly_mean_method=DERIVATION,model_aqi_method=METHOD,
                  analysis_semantics='EAC4_reanalysis',source_version='EAC4-hourly-v1',
                  pollutants={'pm2p5':'pm25','pm10':'pm10','co':'co','no2':'no2','so2':'so2','o3':'o3'},
                  vertical_support=method_policy(METHOD)['vertical'])
    def __init__(self):
        self.outputs={}
        self.model_endpoints=[dict(series_id='s',metric_id=p,pollutant=p,source_dataset='dataset',
            vertical_support=method_policy(METHOD)['vertical'][p],unit='ug/m3',spatial_representation='area_estimate',
            source_resolution_minutes=60,temporal_support='instantaneous',quality_status='ok',
            input_snapshot_id=123,spatial_coverage_ratio=1.,value=25. if p in ('pm25','pm10') else 0.,
            hour_start_utc=(self.start+i*HOUR).replace(tzinfo=None))
            for i in range(25) for p in ['pm25','pm10','co','no2','so2','o3']]
    def write(self,name,rows):self.outputs[name]=rows

class MaterializationTests(unittest.TestCase):
    def test_real_builder_lineage_daily_hourly_and_replay(self):
        build=Build();before=copy.deepcopy(build.model_endpoints)
        materialize_model(build)
        self.assertEqual(len(build.outputs['fact_air_quality_hourly_estimated']),144)
        self.assertEqual(len(build.outputs['fact_model_aqi_hourly']),24)
        self.assertEqual(build.outputs['fact_model_aqi_daily'][0]['aqi'],50)
        self.assertIsNone(build.outputs['fact_model_aqi_hourly'][0]['aqi'])
        self.assertEqual(build.outputs['fact_model_aqi_hourly'][1]['aqi'],50)
        self.assertIn('123',build.outputs['fact_model_aqi_daily'][0]['input_lineage_json'])
        saved=copy.deepcopy(build.outputs);materialize_model(build)
        self.assertEqual(saved,build.outputs);self.assertEqual(before,build.model_endpoints)
    def test_deleted_endpoint_invalidates_both_intervals_and_daily(self):
        build=Build();missing=(build.start+12*HOUR).replace(tzinfo=None)
        build.model_endpoints=[r for r in build.model_endpoints if r['hour_start_utc']!=missing]
        materialize_model(build)
        absent=[r for r in build.outputs['fact_air_quality_hourly_estimated'] if r['value'] is None]
        self.assertEqual(len(absent),12)
        self.assertTrue(all(r['missing_reason']=='missing_endpoint' for r in absent))
        self.assertIsNone(build.outputs['fact_model_aqi_daily'][0]['aqi'])

    def test_full_nowcast_halo_is_used_but_never_published_as_intervals(self):
        import json
        build=Build()
        for row in list(build.model_endpoints[:6]):
            for i in range(1,12):
                build.model_endpoints.append(dict(row,hour_start_utc=(build.start-i*HOUR).replace(tzinfo=None)))
        materialize_model(build)
        self.assertEqual(len(build.outputs['fact_air_quality_hourly_estimated']),144)
        self.assertTrue(all(r['aqi']==50 for r in build.outputs['fact_model_aqi_hourly']))
        first=json.loads(build.outputs['fact_model_aqi_hourly'][0]['metadata_json'])
        self.assertEqual([c['input_count'] for c in first['components']],[12,12,1,1,1,1])
        rows=build.outputs['fact_air_quality_hourly_estimated']
        self.assertEqual(min(r['interval_start_utc'] for r in rows),build.start)
        self.assertEqual(max(r['interval_end_utc'] for r in rows),build.end)
