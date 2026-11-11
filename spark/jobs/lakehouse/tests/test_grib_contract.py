"""Preserved GRIB clock, unit and coordinate regressions on canonical helpers.

Extracted from the retired wide-cube driver tests; the original source remains
in docs/audit/pre-consolidation. These contracts still govern native ingestion.
"""
import unittest
from datetime import timezone, timedelta
import grib as cams
import identities as common
from physics import GASES
from cams_fixtures import messages

class GribContractTests(unittest.TestCase):
    def test_hourly_analysis_keeps_real_instants(self):
        for hour in range(24):
            meta = messages()['sp'][0]
            meta.update(dataTime=hour*100, validityTime=hour*100)
            self.assertEqual(cams.valid_time(meta).astimezone(timezone.utc).hour, hour)
        meta['stepType'] = 'avg'
        with self.assertRaises(common.DataQualityError):
            cams.valid_time(meta)

    def test_aligns_surface_and_hybrid_sections_by_ordered_coordinates(self):
        coordinates, aligned = {}, {}
        _, _, grid_id, _ = cams.align_grid_messages(messages(), coordinates, aligned)
        self.assertEqual(grid_id, "surface-grid")
        self.assertEqual(aligned["hybrid-grid"], grid_id)
        subsequent = {column: (*message[:4], None) for column, message in messages().items()}
        self.assertEqual(cams.align_grid_messages(subsequent, coordinates, aligned)[2], grid_id)

    def test_rejects_different_coordinate_order(self):
        source = messages()
        source["co"] = (*source["co"][:4], ([10.0, 10.0], [105.75, 105.0]))
        with self.assertRaisesRegex(cams.DataQualityError, "coordinates conflict"):
            cams.align_grid_messages(source, {}, {})

    def test_rejects_different_times(self):
        source = messages()
        value = source["co"]
        source["co"] = (value[0], value[1] + timedelta(hours=3), *value[2:])
        with self.assertRaisesRegex(cams.DataQualityError, "different times"):
            cams.align_grid_messages(source, {}, {})

    def test_rejects_unverified_grid(self):
        source = messages()
        source["co"] = (*source["co"][:4], None)
        with self.assertRaisesRegex(cams.DataQualityError, "no verified horizontal"):
            cams.align_grid_messages(source, {}, {})

    def test_gas_concentration_and_humidity_remain_distinct(self):
        for column in GASES:
            self.assertEqual(
                cams.measurement_contract(messages()[column][0]),
                ("mass_concentration", "ug/m3", None, None),
            )
        self.assertEqual(
            cams.measurement_contract(messages()["q_model"][0]),
            ("specific_humidity", "kg/kg", 1.0, 0.0),
        )

    def test_valid_time_preserves_utc_instant_and_checks_reference_and_step(self):
        source = messages()["co"][0]
        self.assertEqual(cams.valid_time(source).isoformat(), "2003-01-01T07:00:00+07:00")
        for key, value in (("step", 3), ("dataType", "fc"), ("dataTime", 300),
                           ("validityTime", 100)):
            with self.subTest(key=key), self.assertRaises(cams.DataQualityError):
                cams.valid_time(dict(source, **{key: value}))
