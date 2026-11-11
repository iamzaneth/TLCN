"""Compare analytical content of two real, pinned AQ Lakehouse publications.

Only lineage_json and batch_id are excluded: these track processing identity.
EXCEPT ALL in both directions detects duplicate multiplicity and missing states.
"""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.repositories.gold.client import TrinoClient
from app.repositories.history import HistoryRepository

parser=argparse.ArgumentParser()
parser.add_argument('--baseline',required=True)
args=parser.parse_args()
client=TrinoClient('http://127.0.0.1:8083',timeout=120)
history=HistoryRepository(client)
before=history.resolve(args.baseline);after=history.resolve()
report={'baseline':before['publication_id'],'current':after['publication_id'],'excluded_columns':['lineage_json','batch_id'],'tables':{}}
for name in ('aqi_hourly','aqi_daily','aqi_period','fact_pollutant_measurement','fact_environmental_measurement','fact_pollutant_iaqi','fact_emission','fact_data_quality','fact_regulatory_exceedance'):
    physical={'aqi_hourly':'fact_aqi_hourly','aqi_daily':'fact_aqi_daily','aqi_period':'fact_aqi_period'}.get(name,name)
    columns=client.query("SELECT column_name FROM iceberg.information_schema.columns WHERE table_schema='aq_gold' AND table_name='"+physical+"' ORDER BY ordinal_position")
    projection=','.join('"'+r['column_name']+'"' for r in columns if r['column_name'] not in ('lineage_json','batch_id'))
    left='SELECT '+projection+' FROM '+history.pinned(before,name)
    right='SELECT '+projection+' FROM '+history.pinned(after,name)
    difference=client.query('SELECT count(*) differences FROM (('+left+' EXCEPT ALL '+right+') UNION ALL ('+right+' EXCEPT ALL '+left+'))')[0]['differences']
    report['tables'][name]={'different_rows':difference}
Path('reports/gold/aq_lakehouse/refinement/full-replay-comparison.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
assert all(r['different_rows']==0 for r in report['tables'].values()),'Full/replay analytical content differs'
