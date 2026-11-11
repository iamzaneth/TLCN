#!/usr/bin/env python3
"""Read-only latency and retained-pin checks on the actual completed CAMS month."""
import argparse,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from app.repositories.gold.client import TrinoClient

def main():
    p=argparse.ArgumentParser();p.add_argument('--trino',required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    state=json.loads((ROOT/'reports/acceptance/scaling-final-validation.json').read_text())
    namespace=state['chunk_namespace']
    if not namespace.startswith('aq_acceptance_scaling_chunks_'):raise ValueError('Requires isolated month namespace')
    c=TrinoClient(args.trino,timeout=120)
    current=c.query('SELECT publication_id,snapshots_json FROM iceberg.'+namespace+'.g_current')[0]
    assert current['publication_id']==state['final_publication_id']
    pins=json.loads(current['snapshots_json']);assert len(pins)==28
    readable=[]
    for table,pin in pins.items():
        sql='SELECT count(*) n FROM '+table.replace('nessie.','iceberg.',1)+' FOR VERSION AS OF '+str(pin)
        readable.append(dict(table=table,snapshot_id=pin,rows=c.query(sql)[0]['n']))
    queries=[
        'SELECT count(*) n,min(hour_start_utc) first_hour,max(hour_start_utc) last_hour FROM iceberg.'+namespace+'.g_fact_aqi_hourly',
        "SELECT series_id,count(*) n,avg(value) mean_aqi FROM iceberg."+namespace+".g_fact_aqi_hourly WHERE hour_start_utc>=TIMESTAMP '2004-02-07 17:00:00' AND hour_start_utc<TIMESTAMP '2004-02-14 17:00:00' GROUP BY series_id",
        'SELECT period_grain,period_start,count(*) n,sum(valid_days) valid_days FROM iceberg.'+namespace+'.g_fact_aqi_period GROUP BY 1,2']
    samples=[]
    for sql in queries:
        for repeat in range(3):
            start=time.perf_counter();rows=c.query(sql)
            samples.append(dict(sql=sql,repeat=repeat,seconds=time.perf_counter()-start,result_rows=len(rows),first_row=rows[0] if rows else None))
    args.output.write_text(json.dumps(dict(publication_id=current['publication_id'],pins_read=readable,samples=samples,limitations='Three observations per query after pin reads; no cold-cache or reliable tail-latency claim'),indent=2,default=str)+'\n')
    print(json.dumps(dict(readable_pins=len(readable),query_samples=len(samples))))

if __name__=='__main__':main()
