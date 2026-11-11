import unittest
from datetime import datetime,timezone
from lakehouse_config import daily_window,resolve_supabase_daily_window

class DailyWindowTests(unittest.TestCase):
    def test_manual_business_date_overrides_interval(self):
        interval = datetime(2026, 11, 4, 15, 44, tzinfo=timezone.utc)
        result = resolve_supabase_daily_window(interval, {"business_date": "2026-11-05"})
        self.assertEqual(result["business_date"], "2026-11-05")
        self.assertEqual(result["window_start_utc"], "2026-11-04T17:00:00Z")
        self.assertEqual(result["window_end_utc"], "2026-11-05T17:00:00Z")
        self.assertEqual(resolve_supabase_daily_window(interval, {})["business_date"], "2026-11-03")
        self.assertEqual(resolve_supabase_daily_window(interval, {"business_date": ""})["business_date"], "2026-11-03")

    def test_invalid_manual_business_date_is_rejected(self):
        interval = datetime(2026, 11, 4, tzinfo=timezone.utc)
        for value in ("2026-02-30", "20261105", 123):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
                resolve_supabase_daily_window(interval, {"business_date": value})

    def test_airflow_interval_is_normalized_to_vietnam_day(self):
        result = daily_window(datetime(2026, 10, 28, 17, 30, tzinfo=timezone.utc))
        self.assertEqual(result["business_date"], "2026-10-28")
        self.assertEqual(result["window_start_utc"], "2026-10-27T17:00:00Z")
        self.assertEqual(result["window_end_utc"], "2026-10-28T17:00:00Z")
        self.assertEqual(result["ingestion_date"], "2026-10-29")
        self.assertIn("20261027T170000Z", result["waqi_batch_id"])
        prefixes = result["rclone_hour_prefixes"].split(",")
        self.assertEqual(len(prefixes), 24)
        self.assertEqual(prefixes[0], "2026/10/27/17")
        self.assertEqual(prefixes[-1], "2026/10/28/16")
