import copy, json, unittest

from datetime import date, timedelta

from pathlib import Path

from aqi.engine import HOUR, local_day_bounds

from aqi.model import estimate, calculate, METHOD, PROFILE, method_policy

DAY = date(2003, 1, 3)

START, END = local_day_bounds(DAY)

VALUES = dict(pm25=25.0, pm10=50.0, co=30000.0, no2=200.0, so2=350.0, o3=200.0)

def inputs(values=None):
    values = values or VALUES
    vertical = method_policy(METHOD)['vertical']
    rows = {}
    for i in range(-11, 25):
        h = START + i * HOUR
        for p, value in values.items():
            rows[h, p] = dict(series_id='s', metric_id=p, pollutant=p, source_dataset='d', source_version='EAC4-hourly-v1', unit='ug/m3', vertical_support=vertical[p], spatial_representation='area_estimate', source_resolution_minutes=60, analysis_semantics='EAC4_reanalysis', hour_start_utc=h, temporal_support='instantaneous', quality_status='ok', value=value, input_snapshot_id=123, spatial_coverage_ratio=1.0)
    return rows

def intervals(source):
    result = {}
    for (h, p), left in source.items():
        if h < END:
            r = estimate(h, left, source.get((h + HOUR, p)), True)
            result[h, p] = dict(r, vertical_support=left['vertical_support'])
    return result

class SixPollutantTests(unittest.TestCase):

    def test_six_hourly_components_and_seven_daily_bases(self):
        rows = intervals(inputs())
        cs, overall = calculate('hourly', START, rows)
        self.assertEqual(len(cs), 6)
        self.assertEqual(overall['included_pollutants'], list(VALUES))
        self.assertEqual(overall['excluded_pollutants'], [])
        self.assertEqual(overall['aqi'], 100)
        self.assertEqual(overall['dominant_pollutants'], ['co', 'no2', 'o3', 'so2'])
        cs, overall = calculate('daily', DAY, rows)
        self.assertEqual(len(cs), 7)
        self.assertEqual(overall['aqi'], 188)
        self.assertEqual(overall['dominant_pollutants'], ['o3'])
        self.assertTrue(all((c['input_count'] == 24 for c in cs)))

    def test_each_gas_can_dominate(self):
        for p, value in dict(co=45000.0, no2=700.0, so2=550.0, o3=300.0).items():
            with self.subTest(p=p):
                values = dict(pm25=25.0, pm10=50.0, co=0.0, no2=0.0, so2=0.0, o3=0.0)
                values[p] = value
                cs, overall = calculate('hourly', START, intervals(inputs(values)))
                self.assertEqual(overall['aqi'], 150)
                self.assertEqual(overall['dominant_pollutants'], [p])

    def test_retired_method_is_rejected_without_mutating_estimates(self):
        rows = intervals(inputs())
        saved = copy.deepcopy(rows)
        with self.assertRaisesRegex(ValueError, 'Only six-pollutant'):
            calculate('daily', DAY, rows, method_version='cams-model-aqi-trapezoidal-v1')
        self.assertEqual(calculate('daily', DAY, rows)[1]['aqi'], 188)
        self.assertEqual(rows, saved)

    def test_incomplete_ozone_window_cannot_enter_daily_maximum(self):
        values = dict(pm25=25.0, pm10=50.0, co=0.0, no2=0.0, so2=0.0, o3=200.0)
        rows = intervals(inputs(values))
        del rows[START - 7 * HOUR, 'o3']
        cs, overall = calculate('daily', DAY, rows)
        ozone = [r for r in cs if r['pollutant'] == 'o3']
        self.assertEqual([r['input_count'] for r in ozone], [24, 23])
        self.assertEqual(overall['aqi'], 50)
        self.assertNotIn('o3', overall['dominant_pollutants'])

    def test_missing_gas_endpoint_is_not_filled(self):
        source = inputs()
        del source[START + HOUR, 'no2']
        rows = intervals(source)
        self.assertIsNone(rows[START, 'no2']['value'])
        self.assertEqual(rows[START, 'no2']['missing_reason'], 'missing_endpoint')
        cs, _ = calculate('hourly', START, rows)
        self.assertIsNone(next((c for c in cs if c['pollutant'] == 'no2'))['sub_index'])

    def test_wrong_gas_vertical_support_remains_ineligible(self):
        rows = intervals(inputs())
        rows[START, 'no2']['vertical_support'] = 'model_surface'
        cs, _ = calculate('hourly', START, rows)
        self.assertIsNone(next((c for c in cs if c['pollutant'] == 'no2'))['sub_index'])

    def test_missing_pm_still_blocks_overall_even_with_valid_gases(self):
        rows = {k: r for k, r in intervals(inputs()).items() if k[1] not in ('pm25', 'pm10')}
        self.assertIsNone(calculate('hourly', START, rows)[1]['aqi'])
