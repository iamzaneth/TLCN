"""Real local Lakehouse query validation + reproducible in-process API benchmark."""
import asyncio
from datetime import datetime,timezone,timedelta
import json
from pathlib import Path
import platform
import statistics
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.repositories.gold.client import TrinoClient
from app.repositories.history import HistoryRepository
from app.core.config import Settings
from app.main import create_app
from httpx import AsyncClient,ASGITransport

async def main():
    root=Path('reports/gold/aq_lakehouse');root.mkdir(parents=True,exist_ok=True)
    client=TrinoClient('http://127.0.0.1:8083',timeout=120);h=HistoryRepository(client);c=h.resolve()
    report={'kind':'real-local-data-not-production','publication_id':c['publication_id'],'snapshots':c['snapshots'],
        'environment':{'python':platform.python_version(),'processor':platform.machine(),'spark':'local[1], driver-memory=2g'},
        'methodology':'first request has no application history cache; subsequent warm repeats; underlying Trino/OS caches are not flushed',
        'tables':{},'queries':{},'api':{}}
    for qualified,pinned in c['snapshots'].items():
        trino=qualified.replace('nessie.','iceberg.',1)
        schema,name=qualified.split('.')[1:]
        files=client.query('SELECT count(*) files,sum(file_size_in_bytes) bytes,sum(record_count) records FROM iceberg.'+schema+'."'+name+'$files"')
        manifests=client.query('SELECT count(*) manifests,sum(length) manifest_bytes FROM iceberg.'+schema+'."'+name+'$manifests"')
        report['tables'][qualified]={'snapshot_id':pinned,'head_files':files,'head_manifests':manifests}
    sql='SELECT series_id,year(local_date) year,avg(value) direct_mean,count(value) valid_days FROM '+h.pinned(c,'aqi_daily')+' WHERE is_eligible GROUP BY series_id,year(local_date)'
    direct=client.query(sql);stored=client.query("SELECT series_id,year(period_start) year,value,valid_days FROM "+h.pinned(c,'aqi_period')+" WHERE period_grain='yearly'")
    lookup={(r['series_id'],r['year']):r for r in stored}
    for row in direct:
        other=lookup[row['series_id'],row['year']]
        assert other['valid_days']==row['valid_days']
        assert other['value'] is not None and abs(other['value']-row['direct_mean'])<1e-10
    report['annual_reconciliation']={'eligible_series_years':len(direct),'mismatches':0}
    # Independent byte-source reconciliation: scheduled Ninjas slots, without
    # importing the transformation implementation under test.
    base=Path('data/supabase-sync/full-day-20261105/provider-manifests')
    if (base/'inventory.json').exists():
        slots={}
        for run in json.loads((base/'inventory.json').read_text())['runs']:
            if run['source']!='api_ninjas':continue
            manifest=json.loads((base/run['manifest_relative_path']).read_text())
            stamp=datetime.fromisoformat(manifest['scheduled_hour_utc'].replace('Z','+00:00'))
            if (stamp+timedelta(hours=7)).date().isoformat()!='2026-11-05':continue
            for record in manifest['records']:
                if record.get('outcome')!='valid' or record['validation_status']!='valid':continue
                raw=json.loads((base/record['raw_object_path']).read_text())
                key=(str(record['location_key']),stamp.isoformat())
                value=float(raw['overall_aqi'])
                assert key not in slots or slots[key]==value,('ambiguous raw slot',key)
                slots[key]=value
        expected={}
        for (key,_),value in slots.items():expected.setdefault(key,[]).append(value)
        sql="SELECT d.*,json_extract_scalar(l.metadata_json,'$.source_key') source_key FROM "+h.pinned(c,'aqi_daily')+" d JOIN "+h.pinned(c,'series')+" s ON d.series_id=s.series_id JOIN "+h.pinned(c,'location')+" l ON s.location_id=l.location_id WHERE s.source_system='api_ninjas' AND d.local_date=DATE '2026-11-05'"
        verified=client.query(sql)
        assert len(verified)==len(expected)==34
        for row in verified:
            values=expected[row['source_key']];total=sum(values)
            assert row['valid_hours']==len(values) and row['sum_hourly_aqi']==total
            assert row['is_eligible'] and abs(row['value']-total/len(values))<1e-10
        report['real_ninjas_daily_reconciliation']={'local_date':'2026-11-05','series':len(verified),'selected_slots':len(slots),'fractional_daily_values':sum(r['value']!=int(r['value']) for r in verified),'mismatches':0,'rows':verified}
        waqi_slots={}
        for run in json.loads((base/'inventory.json').read_text())['runs']:
            if run['source']!='waqi':continue
            manifest=json.loads((base/run['manifest_relative_path']).read_text())
            for record in manifest['records']:
                if record.get('outcome') not in ('valid','partial'):continue
                raw=json.loads((base/record['raw_object_path']).read_text())['data']
                stamp=datetime.fromisoformat(raw['time']['iso'].replace('Z','+00:00'))
                local=stamp.astimezone(timezone(timedelta(hours=7)))
                if local.date().isoformat()!='2026-11-05':continue
                key=(str(record['requested_source_uid']),local.replace(minute=0,second=0,microsecond=0))
                value=float(raw['aqi']) if record['validation_status']=='valid' and str(raw['aqi']).isdigit() else None
                if key not in waqi_slots or stamp>waqi_slots[key][0]:waqi_slots[key]=(stamp,value)
                elif stamp==waqi_slots[key][0]:assert value==waqi_slots[key][1],('ambiguous WAQI source observation',key)
        waqi_expected={}
        for (key,_),(_,value) in waqi_slots.items():
            if value is not None:waqi_expected.setdefault(key,[]).append(value)
        waqi_rows=client.query(sql.replace("s.source_system='api_ninjas'","s.source_system='waqi'"))
        if waqi_rows:
            for row in waqi_rows:
                values=waqi_expected.get(row['source_key'],[])
                assert row['valid_hours']==len(values)
                assert (row['sum_hourly_aqi'] or 0)==sum(values)
                assert row['is_eligible']==(len(values)>=18)
                if row['is_eligible']:assert abs(row['value']-sum(values)/len(values))<1e-10
                else:assert row['value'] is None
            report['real_waqi_daily_reconciliation']={'series':len(waqi_rows),'eligible':sum(r['is_eligible'] for r in waqi_rows),'selected_valid_slots':sum(r['valid_hours'] for r in waqi_rows),'mismatches':0,'rows':waqi_rows}
    for label,options in [('province_daily',dict(source_system='cams',location_grain='province',start='2003-01-02',end='2003-02-02')),
        ('station_yearly',dict(source_system='waqi',location_grain='station',granularity='yearly',start='2014-01-01',end='2027-01-01')),
        ('ninjas_daily',dict(source_system='api_ninjas',granularity='daily',start='2026-11-05',end='2026-11-06'))]:
        samples=[]
        for i in range(6):
            t=time.perf_counter();result=h.history(publication_id=c['publication_id'],limit=25000,**options)
            samples.append(time.perf_counter()-t)
        report['queries'][label]={'first_seconds':samples[0],'warm_p50_seconds':statistics.median(samples[1:]),
            'warm_p95_seconds':sorted(samples[1:])[-1],'samples':samples,'rows':len(result['rows']),'filters':options,
            'last_trino_query_id':client.last_query_id,'last_trino_stats':client.last_stats}
    app=create_app(Settings(gold_trino_uri='http://127.0.0.1:8083'))
    async with AsyncClient(transport=ASGITransport(app=app),base_url='http://test') as api:
        for path in ['/api/history/series?source_system=cams&granularity=daily&start=2003-01-02&end=2003-02-02&limit=2000',
            '/api/history/catalog','/api/history/emissions?gas=co2&aggregation_level=totals&start=2025-01-01&end=2025-04-01',
            '/api/dashboard?source=cams&resolution=daily&start=2003-01-02&end=2003-01-03']:
            timings=[]
            for i in range(6):
                t=time.perf_counter();response=await api.get(path);timings.append(time.perf_counter()-t)
                assert response.status_code==200,(path,response.status_code,response.text[:500])
            report['api'][path]={'status':200,'first_seconds':timings[0],'warm_p50_seconds':statistics.median(timings[1:]),
                'warm_p95_seconds':max(timings[1:]),'samples':timings}
    report['completed_at_utc']=datetime.now(timezone.utc).isoformat()
    (root/'clean-validation-benchmark.json').write_text(json.dumps(report,indent=2,default=str)+'\n')
    print(json.dumps({'publication_id':c['publication_id'],'annual_reconciliation':report['annual_reconciliation'],'api_cases':len(report['api']),'tables':len(report['tables'])}))

if __name__=='__main__':asyncio.run(main())
