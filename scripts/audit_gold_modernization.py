"""Read-only current Gold evidence. No release publication or source mutations.

Run with PYTHONPATH=backend using the backend Python environment. Failure evidence
is recorded per query, so inaccessible pilot/production namespaces remain explicit.
"""
import argparse,json,time
from pathlib import Path
from datetime import datetime,timezone
from app.repositories.gold.client import TrinoClient
from app.repositories.gold.serving import GoldServingRepository
from app.repositories.gold.history import GoldHistoryRepository


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--uri',default='http://127.0.0.1:8083')
    p.add_argument('--schemas',nargs='+',default=['gold','gold_pilot'])
    p.add_argument('--output',default='reports/gold/aqi_historical_optimization/live-audit.json')
    args=p.parse_args()
    evidence=dict(checked_at_utc=datetime.now(timezone.utc).isoformat(),schemas={})
    for schema in args.schemas:
        client=TrinoClient(args.uri,timeout=10)
        serving=GoldServingRepository(client,schema)
        result={};evidence['schemas'][schema]=result
        try:
            context=GoldHistoryRepository(serving).resolve()
            result.update(timeline_id=context['timeline_id'],segments=context['segments'])
        except Exception as exc:
            result['timeline_error']=str(exc)
        def query(label,sql):
            begin=time.monotonic()
            try:result[label]=dict(rows=client.query(sql),seconds=time.monotonic()-begin,stats=client.last_stats)
            except Exception as exc:result[label]=dict(error=str(exc),seconds=time.monotonic()-begin)
        query('releases','SELECT release_id,channel,scope_start_utc,scope_end_utc,output_snapshots_json,validation_json FROM '+serving.prefix+'gold_release')
        for table in ['fact_air_quality_hourly','fact_aqi_hourly','fact_model_aqi_hourly','fact_model_aqi_daily','serve_air_quality_daily']:
            query(table+'_files','SELECT count(*) files,sum(file_size_in_bytes) bytes,sum(record_count) records FROM iceberg.'+schema+'."'+table+'$files"')
        if 'segments' in result:
            for i,s in enumerate(result['segments']):
                if s.get('withdrawn'):continue
                query('scope_'+str(i),'SELECT pollutant,temporal_support,source_resolution_minutes,count(*) rows,count(value) valid_values,count(DISTINCT hour_start_utc) hours,min(hour_start_utc) first_hour,max(hour_start_utc) last_hour FROM '+serving.table('fact_air_quality_hourly',s)+" WHERE release_id='"+s['release_id'].replace("'","''")+"' GROUP BY 1,2,3")
    path=Path(args.output);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(evidence,indent=2,default=str)+'\n')

if __name__=='__main__':main()
