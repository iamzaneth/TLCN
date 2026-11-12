"""Inject worker loss and scheduler restart in an owned, bounded Landing run.

Use a freshly bootstrapped acceptance plan, before its first Silver ingestion.
Only the selected run's writer container may be killed; all artifacts remain.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time
from uuid import uuid4
from run_legacy_acceptance import validate_plan
from lakehouse_ops import metadata_sql
from legacy_acceptance_image import task_image_alias

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--timeout',type=int,default=900)
    a=p.parse_args();plan=validate_plan(a.plan.resolve());project=plan['project']
    cmd=['docker','compose','-f',plan['compose'],'-p',project]
    config=json.loads(Path(plan['compose']).read_text())
    alias,image_id=task_image_alias(config['services']['spark-master']['image'])
    assert not metadata_sql(cmd,"SELECT val FROM variable WHERE key='aq_active_build'; SELECT run_id FROM dag_run WHERE state IN ('running','queued');").strip()
    run_id='legacy-recovery-'+uuid4().hex;dag='landing_batch_to_gold'
    token=hashlib.sha256((dag+'|'+run_id).encode()).hexdigest()
    output=ROOT/'reports/legacy-acceptance'/project/('scheduler-recovery-'+uuid4().hex[:8])
    output.mkdir(parents=True)
    policy=ROOT/'.local'/('cleanroom-legacy-policy-'+uuid4().hex[:8]);policy.mkdir()
    code='from datetime import timedelta\ndef task_policy(task):\n    task.retry_delay=timedelta(seconds=1)\n    task.retry_exponential_backoff=False\n'
    (policy/'airflow_local_settings.py').write_text(code)
    scheduler=project+'-recovery-scheduler'
    def call(args,**kwargs):return subprocess.run(args,check=True,**kwargs)
    def snapshot():
        sql="SELECT json_build_object('state',state)::text FROM dag_run WHERE dag_id='"+dag+"' AND run_id='"+run_id+"';"
        values=metadata_sql(cmd,sql).strip()
        state=json.loads(values)['state'] if values else None
        tasks=metadata_sql(cmd,"SELECT json_build_object('task',task_id,'map',map_index,'state',state,'tries',try_number)::text FROM task_instance WHERE dag_id='"+dag+"' AND run_id='"+run_id+"' ORDER BY task_id,map_index;")
        return state,[json.loads(line) for line in tasks.splitlines() if line.startswith('{')]
    events=[];killed=False;restarted=False;success=False;error=None;started=time.monotonic()
    try:
        with (output/'execution.log').open('w') as log:
            call(cmd+['stop','--timeout','10','airflow-scheduler'],stdout=log,stderr=subprocess.STDOUT)
            call(cmd+['run','-d','--no-deps','--name',scheduler,
                '--volume',str(policy)+':/opt/airflow/config:ro',
                '-e','LAKEHOUSE_SPARK_IMAGE='+alias,
                '-e','AIRFLOW__SCHEDULER__SCHEDULER_ZOMBIE_TASK_THRESHOLD=10',
                '-e','AIRFLOW__SCHEDULER__ZOMBIE_DETECTION_INTERVAL=5',
                '-e','AIRFLOW__SCHEDULER__ORPHANED_TASKS_CHECK_INTERVAL=5',
                'airflow-scheduler','scheduler'],stdout=log,stderr=subprocess.STDOUT)
            check="import sys; sys.path.insert(0,'/opt/airflow/dags'); from airflow.models import DagBag; d=DagBag('/opt/airflow/dags',include_examples=False).dags['landing_batch_to_gold']; assert d.get_task('bronze_to_silver.waqi').retry_delay.total_seconds()==1"
            call(['docker','exec',scheduler,'python','-c',check],stdout=log,stderr=subprocess.STDOUT)
            call(['docker','exec',scheduler,'airflow','dags','unpause',dag],stdout=log,stderr=subprocess.STDOUT)
            call(['docker','exec',scheduler,'airflow','dags','trigger',dag,'--run-id',run_id,'--conf',json.dumps(plan['landing_conf'])],stdout=log,stderr=subprocess.STDOUT)
            previous=None
            while time.monotonic()-started<a.timeout:
                state,tasks=snapshot()
                current=json.dumps([state,tasks],sort_keys=True)
                if current!=previous:
                    events.append(dict(elapsed=time.monotonic()-started,state=state,tasks=tasks));previous=current
                if state in ('success','failed'):
                    assert state=='success','Scheduled DagRun failed'
                    assert killed and restarted,'Run finished before both fault injections'
                    assert metadata_sql(cmd,"SELECT val FROM variable WHERE key='aq_active_build';").strip()=='','Writer lease not released'
                    waqi=next(t for t in tasks if t['task']=='bronze_to_silver.waqi')
                    cams=next(t for t in tasks if t['task']=='publish_cams_gold_chunks' and t['map']==0)
                    assert waqi['tries']>=2 and cams['tries']>=2,(waqi,cams)
                    success=True;break
                target='bronze_to_silver.waqi' if not killed else 'publish_cams_gold_chunks' if not restarted else None
                if target and any(t['task']==target and t['state']=='running' for t in tasks):
                    ids=subprocess.check_output(['docker','ps','-q','--filter','network='+project+'-lakehouse-net','--filter','label=aq.lakehouse.writer=true'],text=True).split()
                    matches=[]
                    for cid in ids:
                        info=json.loads(subprocess.check_output(['docker','inspect',cid]))[0]
                        args=info['Config'].get('Cmd') or []
                        if info['Image']==image_id and '--build-id' in args and args[args.index('--build-id')+1]==token:
                            matches.append(cid)
                    if len(matches)==1:
                        cid=matches[0]
                        if not killed:
                            text=subprocess.check_output(['docker','logs',cid],stderr=subprocess.STDOUT,text=True)
                            if 'FILE_PROGRESS Bronze -> Silver' not in text:
                                time.sleep(1);continue
                            call(['docker','kill','--signal','KILL',cid],stdout=log,stderr=subprocess.STDOUT)
                            killed=True;events.append(dict(injection='worker_loss',container=cid,elapsed=time.monotonic()-started))
                        else:
                            call(['docker','stop','--time','10',scheduler],stdout=log,stderr=subprocess.STDOUT)
                            # An orphaned Docker task can outlive its scheduler.
                            # Keep the lease and wait for that exact writer to
                            # stop before resuming scheduling under the same code.
                            wait_until=time.monotonic()+120
                            while time.monotonic()<wait_until:
                                probe=subprocess.run(['docker','inspect','--format','{{.State.Running}}',cid],capture_output=True,text=True)
                                if probe.returncode or probe.stdout.strip()!='true':break
                                time.sleep(1)
                            else:raise TimeoutError('Orphaned writer still active; scheduler remains stopped and lease retained')
                            call(['docker','start',scheduler],stdout=log,stderr=subprocess.STDOUT)
                            restarted=True;events.append(dict(injection='scheduler_restart',container=scheduler,old_writer_stopped=True,elapsed=time.monotonic()-started))
                time.sleep(1)
            else:raise TimeoutError('Recovery rehearsal timed out; retained run/lease must be inspected before another writer')
    except Exception as exc:error=str(exc)
    finally:
        # Do not kill an in-flight writer or clear a retained lease on failure.
        # Pausing prevents a new scheduled run; the current run remains visible.
        subprocess.run(['docker','exec',scheduler,'airflow','dags','pause',dag],capture_output=True)
        with (output/'scheduler.log').open('w') as stream:
            subprocess.run(['docker','logs',scheduler],stdout=stream,stderr=subprocess.STDOUT)
        if success:
            subprocess.run(['docker','stop','--time','10',scheduler],check=True,capture_output=True)
            subprocess.run(cmd+['start','airflow-scheduler'],check=True,capture_output=True)
        result=dict(status='PASS' if success else 'FAIL',error=error,project=project,run_id=run_id,build_id=token,
            elapsed_seconds=time.monotonic()-started,worker_loss_injected=killed,scheduler_restarted=restarted,
            task_image_id=image_id,policy_sha256=hashlib.sha256(code.encode()).hexdigest(),events=events,retained=True)
        (output/'result.json').write_text(json.dumps(result,indent=2)+'\n')
        (output/'report.md').write_text('# Scheduler/worker recovery\n\nResult: **'+result['status']+'**.\n\n'+
            'Evidence: [result](result.json), [execution](execution.log), [scheduler](scheduler.log).\n\n'+
            'The one-second retry policy applies only to this owned test scheduler. No production definitions were edited.\n')
        print(output/'report.md')
    return 0 if success else 1


if __name__=='__main__':raise SystemExit(main())
