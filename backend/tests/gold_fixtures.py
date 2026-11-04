"""Shared immutable-publication fixture and recording Trino client."""
import json

S=dict(start='2025-12-31T17:00:00Z',end='2026-01-31T17:00:00Z',release_id='r',compatibility_id='lane',
       method_version='reference',snapshots={'mart_air_quality_daily':100},
       series=[dict(series_id='s',source_system='cams',applicability_profile='area_estimate')])

class Client:
    def __init__(self):self.sql=[];self.calls=0
    def query(self,sql):
        self.sql.append(sql)
        if 'gold_timeline' in sql:return [dict(timeline_id='t1',manifest_json=json.dumps(dict(version=1,segments=[S])))]
        if 'gold_serving_manifest' in sql:return [dict(snapshots_json=json.dumps({'serve_air_quality_daily':234}))]
        self.calls+=1
        return [dict(series_id='s',pollutant='pm25',aqi_method_version='reference',applicability_profile='area_estimate',
                     aqi_date_local=d,aqi=None,valid_hours=24) for d in ['2026-01-01','2026-01-02']] if self.calls==1 else []
