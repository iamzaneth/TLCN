import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from inventory_landing import discover,run,inspect

class InventoryTests(unittest.TestCase):

    def test_unknown_and_empty_sources_have_no_invented_normalization(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'landing'
            (root / 'extra/daily').mkdir(parents=True)
            (root / 'ERA5/single_levels').mkdir(parents=True)
            (root / 'extra/daily/source.csv').write_text('date,index\n2026-01-01,20\n')
            data = run(root, Path(folder) / 'report')['datasets']
            unknown = next((d for d in data if d['dataset_id'] == 'extra/daily'))
            self.assertEqual(unknown['readiness'], 'requires_adapter_review')
            self.assertIsNone(unknown['silver_adapter'])
            self.assertEqual(next((d for d in data if d['dataset_id'].startswith('ERA5')))['status'], 'blocked_missing_source')

    def test_corrupt_json_and_csv_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'x.json'
            path.write_text('{')
            with self.assertRaises(ValueError):
                inspect(path)
            path = Path(folder) / 'x.csv'
            path.write_text('a,b\n1,2,3\n')
            self.assertEqual(inspect(path)['status'], 'failed')

    def test_symlinks_are_not_ingested(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'link').symlink_to('/tmp')
            with self.assertRaises(ValueError):
                list(discover(root))
