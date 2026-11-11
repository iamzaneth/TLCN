import unittest
from lakehouse_config import validate_gold_only_conf

class GoldOnlyTests(unittest.TestCase):
    def config(self, **changes):
        return dict(dict(schema='gold_rebuild_cams_v1',dataset_id='actual_dataset',
                         start_date='2003-01-03',end_date='2003-01-10',chunk_days=3),**changes)
    def test_nonoverlapping_end_exclusive_chunks(self):
        result=validate_gold_only_conf(self.config())
        self.assertEqual(result['chunks'],[
            dict(start_date='2003-01-03',end_date='2003-01-06'),
            dict(start_date='2003-01-06',end_date='2003-01-09'),
            dict(start_date='2003-01-09',end_date='2003-01-10')])
    def test_refuses_source_namespace_and_unsafe_names(self):
        for name in ['silver','bronze','gold;drop','gold_pilot']:
            with self.assertRaises(ValueError):validate_gold_only_conf(self.config(schema=name))
    def test_unsupported_overwrite_is_not_silently_ignored(self):
        for option in ['overwrite','delete_old','force','contract']:
            with self.assertRaises(ValueError):validate_gold_only_conf(self.config(**{option:True}))
    def test_invalid_scope_and_chunk_budget(self):
        for changes in [dict(end_date='2003-01-03'),dict(chunk_days=0),dict(chunk_days=31),dict(chunk_days=True)]:
            with self.assertRaises(ValueError):validate_gold_only_conf(self.config(**changes))
    def test_explicit_gold_target_keeps_production_choice_available(self):
        self.assertEqual(validate_gold_only_conf(self.config(schema='gold'))['schema'],'gold')
