import unittest
from test_gold_projection import Client,S
from app.repositories.gold.history import GoldHistoryRepository
from app.repositories.gold.serving import GoldServingRepository
from app.repositories.gold.model_aqi import read,METHOD

class ModelReadTests(unittest.TestCase):
    def test_missing_method_not_replaced_by_reference(self):
        client=Client();repo=GoldHistoryRepository(GoldServingRepository(client))
        result=read(repo,'daily',S['start'],S['end'],'01')
        self.assertEqual(result['rows'],[])
        self.assertEqual(result['missing_scopes'][0]['reason'],'model_method_not_materialized')
    def test_model_read_uses_pinned_fact_and_dimensions(self):
        class ModelClient(Client):
            def query(self,sql):
                rows=super().query(sql)
                if 'gold_timeline' in sql:
                    import json
                    manifest=json.loads(rows[0]['manifest_json'])
                    manifest['segments'][0]['snapshots'].update(fact_model_aqi_daily=200,dim_air_quality_series=201,dim_location=202)
                    rows[0]['manifest_json']=json.dumps(manifest)
                return rows
        client=ModelClient();repo=GoldHistoryRepository(GoldServingRepository(client))
        read(repo,'daily',S['start'],S['end'],'01')
        sql=client.sql[-1]
        for value in [200,201,202]:self.assertIn('FOR VERSION AS OF '+str(value),sql)
        self.assertIn(METHOD,sql);self.assertIn("l.admin_code='01'",sql)

    def test_retired_model_method_rejected_before_query(self):
        client=Client();repo=GoldHistoryRepository(GoldServingRepository(client))
        with self.assertRaisesRegex(ValueError,'Only six-pollutant'):
            read(repo,'daily',S['start'],S['end'],'01',method_version='cams-model-aqi-trapezoidal-v1')
        self.assertEqual(client.sql,[])
    def test_retired_calendar_method_rejected_before_query(self):
        from app.repositories.gold.calendar import aqi_calendar
        client=Client();repo=GoldHistoryRepository(GoldServingRepository(client))
        with self.assertRaisesRegex(ValueError,'Only six-pollutant'):
            aqi_calendar(repo,'01',method_version='cams-model-aqi-trapezoidal-v1')
        self.assertEqual(client.sql,[])
