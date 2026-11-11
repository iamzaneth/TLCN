import unittest
from datetime import datetime, timezone, timedelta, date
from aqi.model import estimate, calculate, invalidation, plan_invalidations, METHOD
from aqi.engine import hourly, HOUR, local_day_bounds

T=datetime(2026,1,1,tzinfo=timezone.utc)

def endpoint(h, value=25., **changes):
    return dict(dict(pollutant='pm25',metric_id='m',series_id='s',source_dataset='d',source_version='v',unit='ug/m3',
        vertical_support='model_surface',spatial_representation='area_estimate',source_resolution_minutes=60,
        analysis_semantics='EAC4_reanalysis',hour_start_utc=h,temporal_support='instantaneous',
        quality_status='ok',value=value,input_snapshot_id=12,spatial_coverage_ratio=1.),**changes)

def derived(h, a=25., b=25.):
    return dict(estimate(h,endpoint(h,a),endpoint(h+HOUR,b),True),vertical_support='model_surface')

class ModelTests(unittest.TestCase):
    def test_constant_linear_and_nonlinear(self):
        for a,b,expected in [(25,25,25),(10,30,20),(0,4,2)]:
            self.assertEqual(derived(T,a,b)['value'],expected)
        # x^2 on [0,2]: true mean 4/3, trapezoid 2; approximation is explicit.
        self.assertNotEqual(derived(T,0,4)['value'],4/3)
    def test_strict_endpoints_and_lineage(self):
        self.assertEqual(estimate(T,None,endpoint(T+HOUR),True)['missing_reason'],'missing_endpoint')
        for changes in [dict(value=-1),dict(value=float('nan')),dict(quality_status='bad'),
                        dict(source_version='other'),dict(hour_start_utc=T+2*HOUR),dict(unit='ppm')]:
            self.assertIsNone(estimate(T,endpoint(T),endpoint(T+HOUR,**changes),True)['value'])
        self.assertEqual(derived(T)['input_snapshot_ids'],[12,12])
        self.assertEqual(estimate(T,endpoint(T),endpoint(T+HOUR))['status'],'unsupported_method')
    def test_reference_unchanged_future_gate_and_pm_nowcast(self):
        source=endpoint(T)
        self.assertIsNone(hourly(T,{(T,'pm25'):source})[1]['aqi'])
        values={(T-i*HOUR,'pm25'):derived(T-i*HOUR) for i in range(12)}
        cs, result=calculate('hourly',T,values)
        self.assertEqual(result['aqi'],50)
        self.assertEqual(result['method_version'],METHOD)
        self.assertEqual(cs[0]['input_count'],12)
        # At start, current interval is not yet available; result only uses past slots.
        cs, _=calculate('hourly',T,values,as_of=T)
        self.assertEqual(cs[0]['input_count'],11)
        self.assertEqual(source['temporal_support'],'instantaneous')
    def test_daily_25_endpoints_boundaries_and_deletion(self):
        for day in [date(2024,2,29),date(2025,12,31)]:
            start,end=local_day_bounds(day)
            values={(start+i*HOUR,'pm25'):derived(start+i*HOUR) for i in range(24)}
            self.assertEqual(calculate('daily',day,values)[1]['aqi'],50)
            del values[start+23*HOUR,'pm25']
            self.assertIsNone(calculate('daily',day,values)[1]['aqi'])
            scope=invalidation([end])
            self.assertLessEqual(scope['start_utc'],end-HOUR)
            self.assertGreater(scope['end_utc'],end+11*HOUR)
    def test_wrong_vertical_support_and_missing_pm_idempotency(self):
        v={(T-i*HOUR,'co'):derived(T-i*HOUR) for i in range(12)}
        self.assertIsNone(calculate('hourly',T,v)[1]['aqi'])
        self.assertEqual(derived(T),derived(T))
        v={(T-i*HOUR,'pm25'):dict(derived(T-i*HOUR),vertical_support='model_level_60') for i in range(12)}
        self.assertIsNone(calculate('hourly',T,v)[1]['aqi'])

    def test_disjoint_corrections_do_not_rebuild_intervening_years(self):
        scopes=plan_invalidations([T,T.replace(year=2030)])
        self.assertEqual(len(scopes),2)
        self.assertLess((scopes[0]['end_utc']-scopes[0]['start_utc']).days,3)

    def test_unavailable_interval_cannot_report_early_aqi(self):
        values={(T-i*HOUR,'pm25'):derived(T-i*HOUR) for i in range(12)}
        self.assertEqual(calculate('hourly',T,values,as_of=T)[1]['missing_reason'],'interval_not_yet_available')
        self.assertIsNone(calculate('hourly',T,values,as_of=T)[1]['aqi'])

    def test_correction_affects_adjacent_intervals(self):
        left=estimate(T-HOUR,endpoint(T-HOUR,10),endpoint(T,30),True)
        right=estimate(T,endpoint(T,30),endpoint(T+HOUR,50),True)
        corrected_left=estimate(T-HOUR,endpoint(T-HOUR,10),endpoint(T,50),True)
        corrected_right=estimate(T,endpoint(T,50),endpoint(T+HOUR,50),True)
        self.assertEqual([left['value'],right['value']],[20,40])
        self.assertEqual([corrected_left['value'],corrected_right['value']],[30,50])
