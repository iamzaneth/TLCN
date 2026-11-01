import unittest
from lakehouse_config import resolve_gold_only_conf

DEFAULTS=dict(schema='gold',dataset_id='real_cams_dataset',chunk_days=14,reset_cams=True)
BOUNDS=dict(first_utc='2003-01-01 00:00:00.000000 UTC',last_utc='2025-12-31 21:00:00.000000 UTC')

class GoldFullScopeTests(unittest.TestCase):
    def test_empty_trigger_defaults_to_all_real_silver_and_reset(self):
        config=resolve_gold_only_conf(None,defaults=DEFAULTS,**BOUNDS)
        self.assertEqual(config['schema'],'gold')
        self.assertTrue(config['reset_cams'])
        self.assertEqual(config['start_date'],'2003-01-01')
        self.assertEqual(config['end_date'],'2026-01-02')
        self.assertEqual(config['scope_mode'],'full_silver_dataset')
        self.assertEqual(len(config['chunks']),601)
        self.assertEqual(config['chunks'][0],dict(start_date='2003-01-01',end_date='2003-01-15'))
        self.assertEqual(config['chunks'][-1]['end_date'],'2026-01-02')
    def test_explicit_safe_smoke_override_preserves_defaults(self):
        c=resolve_gold_only_conf(dict(schema='gold_test_dag_ready',start_date='2003-01-03',end_date='2003-01-04',chunk_days=1,reset_cams=False),defaults=DEFAULTS,**BOUNDS)
        self.assertEqual(len(c['chunks']),1);self.assertFalse(c['reset_cams'])
        self.assertEqual(c['scope_mode'],'explicit');self.assertTrue(DEFAULTS['reset_cams'])
    def test_partial_date_override_is_rejected(self):
        for conf in [dict(start_date='2003-01-03'),dict(end_date='2003-01-04')]:
            with self.assertRaises(ValueError):resolve_gold_only_conf(conf,defaults=DEFAULTS,**BOUNDS)
    def test_empty_or_naive_source_bounds_block_reset(self):
        for a,b in [(None,None),('2003-01-01T00:00:00','2003-01-02T00:00:00Z'),('2003-01-02T00:00:00Z','2003-01-01T00:00:00Z')]:
            with self.assertRaises(ValueError):resolve_gold_only_conf({},defaults=DEFAULTS,first_utc=a,last_utc=b)
    def test_vietnam_day_includes_final_instantaneous_endpoint_day(self):
        c=resolve_gold_only_conf({},defaults=DEFAULTS,first_utc='2024-02-28T17:00:00Z',last_utc='2024-02-29T17:00:00Z')
        self.assertEqual((c['start_date'],c['end_date']),('2024-02-29','2024-03-02'))

    def test_out_of_range_rebuild_is_rejected_before_reset(self):
        with self.assertRaisesRegex(ValueError,'reset is blocked'):
            resolve_gold_only_conf(dict(start_date='2030-01-01',end_date='2030-01-02'),defaults=DEFAULTS,**BOUNDS)
