#!/usr/bin/env python3
"""Execute actual two-provider daily DAG gates only in the audited clean room."""
import argparse,subprocess,json,time,sys,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'scripts')]
from app.repositories.gold.client import TrinoClient
from app.repositories.history import HistoryRepository
from lakehouse_ops import metadata_sql
CMD=['docker','compose','-f',str(ROOT/'.local/cleanroom-rebuild/compose.json'),'-p','aq-cleanroom-cleanroom-rebuild']
R=ROOT/'reports/acceptance'

def current(client):
    h=HistoryRepository(client);p=h.resolve();pins=p['snapshots'];assert len(pins)==28
    return dict(publication_id=p['publication_id'],pins=pins,source_availability=p['source_availability'])

def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',choices=['validated','replay','failure','retry','unavailable','restored'],required=True)
    p.add_argument('--series',default='',help='New evidence series; original artifacts are never overwritten')
    p.add_argument('--logical-hour',type=int,default=10)
    p.add_argument('--staged-root',default='/opt/spark/work-dir/supabase-sync/full-day-20261105')
    args=p.parse_args()
    if args.series and not re.fullmatch('[a-z0-9-]+',args.series):raise ValueError('Unsafe evidence series')
    if not 0<=args.logical_hour<=23:raise ValueError('Invalid logical hour')
    subprocess.run([sys.executable,str(ROOT/'scripts/audit_rebuild_isolation.py')],check=True)
    busy=metadata_sql(CMD,"SELECT val FROM variable WHERE key='aq_active_build'; SELECT run_id FROM dag_run WHERE state IN ('running','queued');")
    if busy.strip():raise ValueError('An existing writer/DagRun owns the clean room; do not start another')
    client=TrinoClient('http://172.20.0.8:8080',timeout=120);before=current(client)
    conf=dict(business_date='2026-11-05',reconcile_days=1,sources=['waqi','api_ninjas'],staged_root=args.staged_root)
    if args.phase=='failure':conf['fail_before_publication']=True
    if args.phase=='unavailable':
        host=ROOT/'.local/cleanroom-rebuild/supabase-sync/location-unavailable-20261105/provider-manifests';host.mkdir(parents=True,exist_ok=True)
        import hashlib
        empty=dict(version=1,source='api_ninjas',scope_start='2026-11-05',scope_end='2026-11-06',runs=[],reporting_inventory=[],availability='no_finalized_runs',selection_verified=True,checked_at_utc='2026-11-11T00:00:00Z',source_selection_sha256=hashlib.sha256(b'[]').hexdigest())
        target=host/'inventory.json'
        if target.exists() and json.loads(target.read_text())!=empty:raise ValueError('Operational absence fixture changed')
        target.write_text(json.dumps(empty,indent=2)+'\n')
        conf['staged_root']={'waqi':conf['staged_root'],'api_ninjas':'/opt/spark/work-dir/supabase-sync/location-unavailable-20261105'}
    index=['validated','replay','failure','retry','unavailable','restored'].index(args.phase)
    logical='2026-11-11T'+str(args.logical_hour).zfill(2)+':'+str(20+index)+':00+00:00'
    stem='location-dag-'+(args.series+'-' if args.series else '')+args.phase
    path=R/(stem+'.log')
    if path.exists():raise ValueError('Evidence path exists; retain it and use a new validation series')
    if metadata_sql(CMD,"SELECT run_id FROM dag_run WHERE dag_id='supabase_daily_to_gold' AND run_id='manual__"+logical+"';").strip():raise ValueError('Logical DagRun already exists; choose a new logical hour')
    started=time.monotonic()
    with path.open('w') as log:
        result=subprocess.run(CMD+['exec','-T','airflow-scheduler','airflow','dags','test','supabase_daily_to_gold',logical,'--conf',json.dumps(conf)],stdout=log,stderr=subprocess.STDOUT)
    after=current(client)
    lease=metadata_sql(CMD,"SELECT val FROM variable WHERE key='aq_active_build';")
    assert not lease.strip(),'DAG did not release its own writer lease'
    record=dict(phase=args.phase,logical_date=logical,run_id='manual__'+logical,conf=conf,exit_code=result.returncode,wall_seconds=time.monotonic()-started,before=before,after=after,lease_released=True)
    code=(ROOT/'scripts/capture_dimensional_airflow.py').read_text()
    state=subprocess.run(CMD+['exec','-T','airflow-scheduler','python'],input=code,text=True,stdout=subprocess.PIPE,check=True)
    # Airflow may emit startup log lines before the final JSON object.
    start=state.stdout.find('{\n');airflow=json.loads(state.stdout[start:]);record['airflow']=airflow
    if args.phase=='failure':
        assert result.returncode!=0 and before['publication_id']==after['publication_id']
        assert before['pins']==after['pins'];record['old_pointer_preserved']=True
    else:assert result.returncode==0,'Actual daily DAG failed; inspect '+str(path)
    if args.phase=='replay':
        record['changed_data_pins']=[q for q,pin in before['pins'].items() if after['pins'][q]!=pin]
        assert not record['changed_data_pins'],'Identical raw replay rewrote data pins'
    readable=[]
    for q,pin in after['pins'].items():
        rows=client.query('SELECT count(*) n FROM '+q.replace('nessie.','iceberg.',1)+' FOR VERSION AS OF '+str(pin))[0]['n']
        readable.append(dict(table=q,snapshot_id=pin,rows=rows))
    record['pins_read']=readable
    events=[]
    for line in path.read_text().splitlines():
        for marker in ('AQ_REBUILT ','AQ_NO_CHANGE ','AQ_DAG_ACTIVATED '):
            if marker in line:
                payload=line.split(marker,1)[1]
                try:events.append(dict(marker=marker.strip(),data=json.loads(payload) if payload.startswith('{') else payload.strip()))
                except ValueError:pass
    record['processing_events']=events
    (R/(stem+'.json')).write_text(json.dumps(record,indent=2,default=str)+'\n')
    print(json.dumps(dict(phase=args.phase,exit_code=result.returncode,publication=after['publication_id'],readable_pins=len(readable),lease_released=True)))

if __name__=='__main__':main()
