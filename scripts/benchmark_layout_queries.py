"""Read-only paired local layout queries; retain actual Trino stats and SQL."""
import json,sys,time,statistics
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.repositories.gold.client import TrinoClient
report=json.loads(Path('reports/consolidation/incremental-benchmark.json').read_text())
client=TrinoClient('http://127.0.0.1:8083',timeout=120)
queries={
 'day':"SELECT series_id,local_date,value FROM {table} WHERE local_date=DATE '2003-01-02' ORDER BY series_id",
 'year':"SELECT series_id,sum(value) total,count(value) samples FROM {table} WHERE local_date>=DATE '2003-01-01' AND local_date<DATE '2004-01-01' GROUP BY series_id ORDER BY series_id",
 'all':"SELECT count(*) rows,sum(value) total FROM {table}"
}
result={'namespace':report['namespace'],'methodology':'Same pinned source content; first plus five warm samples; no cache flush; no production/generalized speedup claim.','layouts':{},'incremental_rewrites':{}}
answers={}
for label,layout in report['layouts'].items():
 table=layout['table'].replace('nessie.','iceberg.',1);measurements={}
 for name,template in queries.items():
  sql=template.format(table=table);samples=[]
  for _ in range(6):
   started=time.perf_counter();rows=client.query(sql);samples.append(dict(seconds=time.perf_counter()-started,query_id=client.last_query_id,stats=client.last_stats,rows=len(rows)))
  # Floating aggregate reduction order can differ by a few ulps; detailed
  # table EXCEPT ALL equality was already established by Spark.
  measurements[name]=dict(sql=sql,first=samples[0]['seconds'],warm_p50=statistics.median(r['seconds'] for r in samples[1:]),warm_p95=max(r['seconds'] for r in samples[1:]),samples=samples)
 result['layouts'][label]=measurements
for name,case in report['cases'].items():
 if case['before_snapshot']==case['after_snapshot']:
  result['incremental_rewrites'][name]={'added_files':0,'removed_files':0}
 else:
  sql='SELECT summary FROM iceberg.'+report['namespace']+'."incremental$snapshots" WHERE snapshot_id='+str(case['after_snapshot'])
  summary=client.query(sql)[0]['summary'];result['incremental_rewrites'][name]={'added_files':int(summary.get('added-data-files',0)),'removed_files':int(summary.get('deleted-data-files',0))}
Path('reports/consolidation/layout-query-benchmark.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({label:{q:{k:v[k] for k in ('warm_p50','warm_p95')} for q,v in m.items()} for label,m in result['layouts'].items()}))
