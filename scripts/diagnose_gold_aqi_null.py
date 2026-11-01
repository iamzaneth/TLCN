"""Read-only, snapshot-pinned diagnosis of the current calculated AQI publication."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app.core.config import Settings
from app.repositories.gold.client import TrinoClient
from app.repositories.gold.serving import GoldServingRepository, ident, literal, timestamp

settings=Settings.from_env()
s=GoldServingRepository(TrinoClient(settings.gold_trino_uri, settings.gold_trino_user),settings.gold_schema,settings.gold_channel)
r=s.resolve()
out={'checked_at_utc':datetime.now(timezone.utc).isoformat(),'release':r,'checks':{}}
def check(key,table,projection,group='',scope=False):
    if table not in r['snapshots']:out['checks'][key]={'unavailable':'absent_from_manifest'};return
    sql='SELECT '+projection+' FROM '+s.prefix+ident(table)+' FOR VERSION AS OF '+str(r['snapshots'][table])+' WHERE release_id='+literal(r['release_id'])
    if scope:sql+=' AND hour_start_utc>='+timestamp(r['scope_start_utc'])+' AND hour_start_utc<'+timestamp(r['scope_end_utc'])
    if group:sql+=' GROUP BY '+group
    rows=s.client.query(sql)
    out['checks'][key]={'sql':sql,'rows':rows}
    print(key,json.dumps(rows,ensure_ascii=False,default=str))
check('input_semantics','fact_air_quality_hourly',
      'pollutant,temporal_support,source_resolution_minutes,unit,quality_status,reference_eligible,count(*) rows,count(value) nonnull_values,min(spatial_coverage_ratio) min_spatial_coverage,min(hour_start_utc) first_hour,max(hour_start_utc) last_hour',
      'pollutant,temporal_support,source_resolution_minutes,unit,quality_status,reference_eligible',True)
check('hourly_components','fact_aqi_pollutant_hourly',
      'pollutant,basis,status,missing_reason,count(*) rows,count(sub_index) valid_indices,min(input_count) min_inputs,max(input_count) max_inputs',
      'pollutant,basis,status,missing_reason',True)
check('hourly_overall','fact_aqi_hourly','status,missing_reason,count(*) rows,count(aqi) valid_aqi','status,missing_reason',True)
check('daily_components','fact_aqi_pollutant_daily',
      'pollutant,basis,status,missing_reason,count(*) rows,count(sub_index) valid_indices,min(input_count) min_inputs,max(input_count) max_inputs',
      'pollutant,basis,status,missing_reason')
check('daily_overall','fact_aqi_daily','status,missing_reason,count(*) rows,count(aqi) valid_aqi','status,missing_reason')
check('mart','mart_air_quality_hourly','source,aqi_status,aqi_missing_reason,count(*) pollutant_rows,count(value) nonnull_concentrations,count(aqi) nonnull_repeated_aqi', 'source,aqi_status,aqi_missing_reason',True)
path=Path('reports/dashboard/gold-only/aqi-null-diagnosis.json')
path.write_text(json.dumps(out,indent=2,default=str))
print('Saved',path)
