import json
import unittest
from reset_cams import plan_reset

class CamsResetTests(unittest.TestCase):
    def release(self, rid='cams', inputs=None, outputs=None):
        return dict(release_id=rid,input_snapshots_json=json.dumps(inputs or {'nessie.silver.cams_cube_standard':1}),output_snapshots_json=json.dumps(outputs or {'fact_air_quality_hourly':2}))
    def timeline(self, sources=('cams',), releases=('cams',)):
        return dict(timeline_id='timeline',manifest_json=json.dumps(dict(version=1,segments=[
            dict(release_id=rid,series=[dict(source_system=source)]) for source,rid in zip(sources,releases)])))
    def test_cams_reset_does_not_target_native_release(self):
        releases=[self.release(),self.release('native',{'nessie.silver.waqi_daily_observation':1},{'fact_waqi_station_daily_native':2})]
        plan=plan_reset(releases,[dict(release_id='cams',source_system='cams')],[self.timeline()])
        self.assertEqual(plan,dict(release_ids=['cams'],timeline_ids=['timeline']))
    def test_retry_discovers_registry_after_dimensions_were_deleted(self):
        self.assertEqual(plan_reset([self.release()],[],[self.timeline()])['release_ids'],['cams'])
    def test_refuses_mixed_source_release_or_timeline(self):
        with self.assertRaises(ValueError):plan_reset([self.release()],[dict(release_id='cams',source_system='waqi')],[])
        with self.assertRaises(ValueError):plan_reset([self.release()],[],[self.timeline(('cams','waqi'),('cams','provider'))])
    def test_refuses_native_outputs_owned_by_cams(self):
        with self.assertRaises(ValueError):plan_reset([self.release(outputs={'fact_waqi_station_daily_native':1})],[],[])
