"""Projection contract tests: immutable pinning, keysets, no stale fallback."""
import base64,json,unittest
from app.repositories.gold.serving import GoldServingRepository
from app.repositories.gold.history import GoldHistoryRepository
from app.repositories.gold.projection import resolve
from app.repositories.base import DataSourceUnavailable

from gold_fixtures import Client

class ProjectionTests(unittest.TestCase):
    def test_daily_keyset_pins_snapshot(self):
        client=Client();repo=GoldHistoryRepository(GoldServingRepository(client))
        page=repo.air_quality('daily',limit=1)
        token=json.loads(base64.urlsafe_b64decode(page['next_cursor']))
        self.assertEqual(token['version'],3)
        self.assertEqual(token['serving_snapshot'],234)
        repo.air_quality('daily',limit=1,cursor=page['next_cursor'])
        self.assertIn('serve_air_quality_daily FOR VERSION AS OF 234',client.sql[-1])
        self.assertNotIn('OFFSET',client.sql[-1]);self.assertIn("DATE '2026-01-01'",client.sql[-1])
        self.assertNotIn('UNION ALL',client.sql[-1])
    def test_no_stale_projection(self):
        class Missing(Client):
            def query(self,sql):
                if 'gold_serving_manifest' in sql:
                    self.sql.append(sql);return []
                return super().query(sql)
        client=Missing();repo=GoldHistoryRepository(GoldServingRepository(client))
        repo.air_quality('daily')
        self.assertIn('mart_air_quality_daily FOR VERSION AS OF 100',client.sql[-1])
    def test_failure_is_not_hidden(self):
        class Broken(Client):
            def query(self,sql):raise DataSourceUnavailable('Trino query deadline exceeded')
        repo=GoldHistoryRepository(GoldServingRepository(Broken()))
        with self.assertRaises(DataSourceUnavailable):resolve(repo,dict(timeline_id='t1'))

    def test_existing_cursor_keeps_canonical_pagination_after_projection_arrives(self):
        import hashlib
        client=Client();repo=GoldHistoryRepository(GoldServingRepository(client))
        signature=hashlib.sha256(json.dumps(['daily','None','None','pm25',None,None,None,None,None,None],sort_keys=True).encode()).hexdigest()
        cursor=base64.urlsafe_b64encode(json.dumps(dict(version=2,timeline_id='t1',signature=signature,offset=1,page=0)).encode()).decode()
        repo.air_quality('daily',cursor=cursor)
        self.assertIn('mart_air_quality_daily FOR VERSION AS OF 100',client.sql[-1])
        self.assertIn('OFFSET 1',client.sql[-1])
