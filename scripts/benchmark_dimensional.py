"""Read-only, snapshot-pinned local Iceberg file/Trino benchmark, no cold-cache claim."""
import json,sys,time,statistics,platform,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.repositories.gold.client import TrinoClient
from app.repositories.history import HistoryRepository
c=TrinoClient('http://127.0.0.1:8083',timeout=120);h=HistoryRepository(c);pub=h.resolve()
report=dict(environment=dict(host=platform.platform(),logical_cpus=os.cpu_count(),spark_driver='2g',spark='3.5.4',iceberg='1.7.1',trino='476',scope='isolated local development, not production'),publication_id=pub['publication_id'],snapshots=pub['snapshots'],methodology='Current-file metadata, first plus five warm samples; no cache flush; P95 uses nearest rank of five warm samples.',files={},queries={})
for qualified,pin in pub['snapshots'].items():
    namespace,physical=qualified.split('.')[1:]
    # Trino does not support time travel on $files. Record the actual working
    # head explicitly and reject concurrent changes; analytical queries use pins.
    meta='iceberg.'+namespace+'."'+physical
    head_query='SELECT snapshot_id FROM '+meta+"$refs\" WHERE name='main'"
    before=c.query(head_query)[0]['snapshot_id']
    sql='SELECT count(*) files,sum(file_size_in_bytes) bytes,min(file_size_in_bytes) min_bytes,max(file_size_in_bytes) max_bytes FROM '+meta+'$files"'
    stats=c.query(sql)[0]
    stats['manifests']=c.query('SELECT count(*) manifests,sum(length) manifest_bytes FROM '+meta+'$manifests"')[0]
    stats['retained_snapshots']=c.query('SELECT count(*) snapshots FROM '+meta+'$snapshots"')[0]['snapshots']
    after=c.query(head_query)[0]['snapshot_id']
    assert before==after,'Concurrent write invalidates file measurement'
    stats.update(measured_head=before,published_pin=pin,head_matches_publication=before==pin)
    report['files'][qualified]=stats

queries={
 'hourly_province_day':"SELECT s.series_id,f.hour_start_utc,f.value FROM "+h.pinned(pub,'aqi_hourly')+" f JOIN "+h.pinned(pub,'series')+" s ON s.series_id=f.series_id JOIN "+h.pinned(pub,'location')+" l ON l.location_id=s.location_id WHERE l.province_id='01' AND s.source_system='cams' AND f.hour_start_utc>=TIMESTAMP '2003-01-01 17:00:00 UTC' AND f.hour_start_utc<TIMESTAMP '2003-01-02 17:00:00 UTC'",
 'daily_calendar':"SELECT f.* FROM "+h.pinned(pub,'aqi_daily')+" f JOIN "+h.pinned(pub,'series')+" s ON s.series_id=f.series_id JOIN "+h.pinned(pub,'location')+" l ON l.location_id=s.location_id WHERE l.province_id='01' AND s.source_system='cams' AND f.local_date>=DATE '2003-01-01' AND f.local_date<DATE '2004-01-01'",
 'yearly_all_provinces':"SELECT f.* FROM "+h.pinned(pub,'aqi_period')+" f JOIN "+h.pinned(pub,'series')+" s ON s.series_id=f.series_id WHERE s.source_system='cams' AND f.period_grain='yearly' AND f.period_start=DATE '2003-01-01'"
}
for label,sql in queries.items():
    samples=[]
    for _ in range(6):
        start=time.perf_counter();rows=c.query(sql);samples.append(dict(seconds=time.perf_counter()-start,rows=len(rows),query_id=c.last_query_id,stats=c.last_stats))
    report['queries'][label]=dict(sql=sql,samples=samples,first_seconds=samples[0]['seconds'],warm_p50_seconds=statistics.median(s['seconds'] for s in samples[1:]),warm_p95_seconds=max(s['seconds'] for s in samples[1:]))
path=Path('reports/gold/aq_lakehouse/refinement/storage-query-benchmark.json');path.write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(dict(publication_id=pub['publication_id'],queries={k:{x:v[x] for x in ('first_seconds','warm_p50_seconds','warm_p95_seconds')} for k,v in report['queries'].items()})))
