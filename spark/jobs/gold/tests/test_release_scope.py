import unittest
from datetime import datetime,timezone,timedelta
from scope import split_inputs,uses_air_quality_timeline

class ReleaseScopeTests(unittest.TestCase):
    def test_36_endpoints_yield_only_24_published_source_hours(self):
        start=datetime(2026,1,1,17,tzinfo=timezone.utc)
        end=start+timedelta(days=1)
        inputs=[dict(hour_start_utc=(start+timedelta(hours=i)).replace(tzinfo=None),value=i)
                for i in range(-11,25)]
        published, reference=split_inputs(inputs,start,end)
        self.assertEqual(len(inputs),36)
        self.assertEqual(len(reference),35)
        self.assertEqual(len(published),24)
        self.assertEqual([r['value'] for r in published],list(range(24)))
        self.assertEqual(reference[0]['value'],-11)
        self.assertEqual(inputs[-1]['value'],24)
    def test_aware_offsets_are_converted_without_relabeling(self):
        start=datetime(2026,1,1,tzinfo=timezone.utc)
        value=start.astimezone(timezone(timedelta(hours=7)))
        row=dict(hour_start_utc=value)
        self.assertEqual(split_inputs([row],start,start+timedelta(hours=1))[0],[row])
        self.assertEqual(row['hour_start_utc'],value)
    def test_pilot_timeline_cannot_activate_in_production_namespace(self):
        self.assertTrue(uses_air_quality_timeline('gold_test_model_aqi_1day','model_aqi_1day'))
        self.assertFalse(uses_air_quality_timeline('gold','model_aqi_1day'))
        self.assertFalse(uses_air_quality_timeline('gold_pilot','model_aqi_1day'))
        self.assertTrue(uses_air_quality_timeline('gold','air_quality'))
