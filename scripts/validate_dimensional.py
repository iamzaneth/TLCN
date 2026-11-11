"""Real pinned dimensional facts and restored API verification; no source writes."""
import argparse
import asyncio
import json
from pathlib import Path
import sys
import time
import statistics
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.repositories.gold.client import TrinoClient
from app.repositories.history import HistoryRepository
from app.main import create_app
from app.core.config import Settings
from app.api.auth import current_profile
from httpx import AsyncClient,ASGITransport

async def main(args):
    root=args.output;root.mkdir(parents=True,exist_ok=True)
    c=TrinoClient(args.trino,timeout=120);h=HistoryRepository(c);pub=h.resolve()
    report={'kind':'real-local-dimensional-not-production','publication_id':pub['publication_id'],'snapshots':pub['snapshots'],'counts':{},'checks':{},'api':{},'benchmarks':{},'methodology':'Pinned real facts; API in-process ASGI; first + five warm samples; Trino/OS caches not flushed.'}
    for qualified,snapshot in pub['snapshots'].items():
        physical=qualified.replace('nessie.','iceberg.',1)+' FOR VERSION AS OF '+str(snapshot)
        report['counts'][qualified]=c.query('SELECT count(*) n FROM '+physical)[0]['n']
    for dimension,key in [('dim_series','series_id'),('dim_metric','metric_id'),('dim_source','source_id'),('dim_location','location_id')]:
        bad=c.query('SELECT count(*) n FROM (SELECT '+key+' FROM '+h.pinned(pub,dimension)+' GROUP BY '+key+' HAVING count(*)>1)')[0]['n']
        assert bad==0,(dimension,bad)
    for fact in ('aqi_hourly','aqi_daily','aqi_period','fact_pollutant_measurement','fact_environmental_measurement','fact_pollutant_iaqi','fact_data_quality','fact_regulatory_exceedance'):
        orphans=c.query('SELECT count(*) n FROM '+h.pinned(pub,fact)+' f LEFT JOIN '+h.pinned(pub,'dim_series')+' s ON f.series_id=s.series_id WHERE s.series_id IS NULL')[0]['n']
        assert orphans==0,(fact,orphans)
    report['checks']['dimensions_and_series_orphans']=0
    relationships=[('dim_series',key,dimension,key) for dimension,key in [('dim_source','source_id'),('dim_location','location_id'),('dim_aqi_method','method_id')]]
    relationships += [(fact,'metric_id','dim_metric','metric_id') for fact in ('fact_pollutant_measurement','fact_environmental_measurement','fact_pollutant_iaqi','fact_emission','fact_regulatory_exceedance')]
    relationships += [('fact_emission','dataset_source_id','dim_source','source_id'),('dim_boundary','admin_unit_id','dim_admin_unit','admin_unit_id'),('aqi_daily','local_date','dim_date','local_date')]
    for fact,key,dimension,reference in relationships:
        bad=c.query('SELECT count(*) n FROM '+h.pinned(pub,fact)+' f LEFT JOIN '+h.pinned(pub,dimension)+' d ON f.'+key+'=d.'+reference+' WHERE d.'+reference+' IS NULL')[0]['n']
        assert bad==0,(fact,key,dimension,bad)
    report['checks']['all_domain_dimension_relationships']=0
    # Full emission content, not just counts/sums that could hide cancellation.
    columns='record_id,dataset_id,aggregation_level,source_id,source_type,sector,subsector,gas,period_start,period_end,period_status,quantity,unit,unit_status,latitude,longitude,source_file_id,source_record,batch_id'
    silver='iceberg.aq_silver.emission FOR VERSION AS OF '+str(pub['snapshots']['nessie.aq_silver.emission'])
    left='SELECT '+columns+' FROM '+silver;right='SELECT '+columns+' FROM '+h.pinned(pub,'fact_emission')
    difference=c.query('SELECT count(*) n FROM (('+left+' EXCEPT ALL '+right+') UNION ALL ('+right+' EXCEPT ALL '+left+'))')[0]['n']
    assert difference==0;report['checks']['emission_full_content_differences']=difference
    bad=c.query("SELECT count(*) n FROM "+h.pinned(pub,'fact_pollutant_measurement')+" WHERE unit='AQI' OR (unit_verification_status='unverified' AND (value IS NOT NULL OR sum_value IS NOT NULL OR minimum IS NOT NULL OR maximum IS NOT NULL OR valid_samples<>0))")[0]['n']
    assert bad==0;report['checks']['invalid_concentration_or_unverified_standardization']=bad
    direct=c.query('SELECT series_id,year(local_date) year,sum(value) total,count(*) days,avg(value) mean FROM '+h.pinned(pub,'aqi_daily')+' WHERE is_eligible GROUP BY 1,2')
    yearly=c.query("SELECT * FROM "+h.pinned(pub,'aqi_period')+" WHERE period_grain='yearly'");lookup={(r['series_id'],int(str(r['period_start'])[:4])):r for r in yearly}
    for r in direct:
        other=lookup[r['series_id'],r['year']]
        assert r['days']==other['valid_days'] and abs(r['mean']-other['value'])<1e-10
    report['checks']['annual_daily_reconciliation']={'series_years':len(direct),'mismatches':0}
    from app.repositories.history_presentation import HistoryPresentation
    presentation=HistoryPresentation(c)
    clocks={}
    for source in ('waqi','api_ninjas'):
        result=presentation.read(resolution='hourly',start='2026-11-05T00:00:00+07:00',end='2026-11-06T00:00:00+07:00',pollutant='aqi',source=source,provider=True,timeline_id=pub['publication_id'],limit=1000)
        assert result['rows'] and not result['next_cursor']
        assert all((r['observation_time'] is not None)==(source=='waqi') for r in result['rows'])
        ambiguous=[r for r in result['rows'] if not r.get('scheduled_at_utc')]
        assert all(source=='waqi' and r['quality_status']=='conflict' and r.get('missing_reason')=='ambiguous_source_revisions' and r['value'] is None for r in ambiguous)
        # A quarantined WAQI identity can have several retrieval slots for one
        # actual observation. Returning one scheduled slot would invent a
        # winning run. Independently verify every underlying raw predecessor.
        frozen=Path(__file__).resolve().parents[1]/'data/landing/providers/full-day-20261105/provider-manifests'
        if ambiguous:
            from datetime import datetime,timezone
            import hashlib
            frozen_runs={r['run_id']:r for r in json.loads((frozen/'inventory.json').read_text())['runs']}
            facts=c.query("SELECT series_id,hour_start_utc,lineage_json FROM "+h.pinned(pub,'aqi_hourly')+" WHERE quality_status='conflict'")
            lookup_conflicts={(r['series_id'],str(r['hour_start_utc'])):json.loads(r['lineage_json']) for r in facts}
            for row in ambiguous:
                lineage=lookup_conflicts[row['series_id'],str(row['period_start'])]
                evidence=lineage['conflicting_source_records'];assert len({e['revision_id'] for e in evidence})>=2
                for item in evidence:
                    run=frozen_runs[item['run_id']];manifest=json.loads((frozen/run['manifest_relative_path']).read_text())
                    assert hashlib.sha256((frozen/run['manifest_relative_path']).read_bytes()).hexdigest()==run['manifest_sha256']
                    candidates=[r for r in manifest['records'] if hashlib.sha256(json.dumps(['waqi/live',r['payload_sha256'],Path(r['raw_object_path']).name],sort_keys=True,separators=(',',':')).encode()).hexdigest()==item['source_file_id']]
                    assert len(candidates)==1
                    payload=(frozen/candidates[0]['raw_object_path']).read_bytes();assert hashlib.sha256(payload).hexdigest()==candidates[0]['payload_sha256']
                    actual=json.loads(payload)['data']['time']['iso']
                    assert datetime.fromisoformat(actual).astimezone(timezone.utc)==datetime.fromisoformat(row['observation_time']).astimezone(timezone.utc)
            report['checks']['quarantined_waqi_clock_evidence']=dict(identities=len(ambiguous),all_raw_predecessors_verified=True,scheduled_clock='NULL when no selected retrieval is authoritative')
        clocks[source]={'selected_slots':len(result['rows']),'actual_time_present':sum(r['observation_time'] is not None for r in result['rows'])}
    report['checks']['provider_actual_vs_scheduled_response_clocks']=clocks
    app=create_app(Settings(gold_trino_uri=args.trino))
    async with AsyncClient(transport=ASGITransport(app=app),base_url='http://local-test') as api:
        for path in ['/api/gold/admin/summary','/api/admin/priorities','/api/expert/catalog']:
            response=await api.get(path);assert response.status_code==401,(path,response.text)
        # Local test dependency only. Production authorization implementation is unchanged.
        app.dependency_overrides[current_profile]=lambda:{'id':'local-test','role':'admin','is_active':True}
        paths=['/api/gold/history/catalog','/api/gold/provider/history/catalog','/api/gold/provider/history/stations','/api/gold/native/waqi/stations',
            '/api/gold/history?resolution=daily&source=cams&start=2003-01-02T00:00:00%2B07:00&end=2003-01-03T00:00:00%2B07:00',
            '/api/gold/model-aqi?resolution=daily&admin_code=01&start=2003-01-02T00:00:00%2B07:00&end=2003-01-03T00:00:00%2B07:00',
            '/api/gold/provinces/01/aqi-calendar?months=1&end=2003-01-31&source=cams',
            '/api/gold/history/quality?source=cams','/api/gold/history/aqi-distribution?source=cams','/api/gold/admin/summary',
            '/api/admin/emissions/catalog','/api/public/emissions/catalog','/api/admin/priorities?year=2003',
            '/api/dashboard?source=cams&resolution=daily&start=2003-01-02&end=2003-01-02',
            '/api/admin/dashboard?source=cams&resolution=daily&start=2003-01-02&end=2003-01-02','/api/expert/catalog',
            '/api/exceedances/summary?mode=historical&source=cams&start=2003-01-02&end=2003-01-02']
        for path in paths:
            start=time.perf_counter();response=await api.get(path);elapsed=time.perf_counter()-start
            report['api'][path]={'status':response.status_code,'seconds':elapsed}
            if response.status_code!=200:report['api'][path]['error']=response.text[:1000]
        for label,path in [('dashboard_daily',paths[13]),('history_daily',paths[4]),('calendar',paths[6])]:
            samples=[]
            for _ in range(6):
                start=time.perf_counter();response=await api.get(path);samples.append(time.perf_counter()-start)
                assert response.status_code==200,(path,response.text[:1000])
            report['benchmarks'][label]={'first_seconds':samples[0],'warm_p50_seconds':statistics.median(samples[1:]),'warm_p95_seconds':max(samples[1:]),'samples':samples,'path':path}
        app.dependency_overrides.clear()
    (root/'dimensional-validation.json').write_text(json.dumps(report,indent=2,default=str)+'\n')
    print(json.dumps({'publication':report['publication_id'],'checks':report['checks'],'api':{p:r['status'] for p,r in report['api'].items()}}))
    assert all(r['status']==200 for r in report['api'].values()),'Restored API integration failure; see JSON'

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trino',default='http://127.0.0.1:8083')
    parser.add_argument('--output',type=Path,default=Path('reports/gold/aq_lakehouse/refinement'))
    asyncio.run(main(parser.parse_args()))
