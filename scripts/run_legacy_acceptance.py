"""Run one explicit phase of a prepared legacy acceptance project.

No full-history mode or teardown exists. Retain volumes, failed containers,
source fixtures and all reports for recovery/review.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from lakehouse_ops import metadata_sql,cli_build_lease
from legacy_acceptance_image import task_image_alias

DAG_TEST_PROGRAM='''
import os,sys
from datetime import timedelta
import json,pendulum
sys.path.insert(0,'/opt/airflow/dags')
from airflow.models import DagBag
from airflow.providers.fab.auth_manager import models as fab_models
assert os.environ.get('LAKEHOUSE_DOCKER_NETWORK','').startswith('aq-legacy-acceptance-')
bag=DagBag('/opt/airflow/dags',include_examples=False)
assert not bag.import_errors, bag.import_errors
dag=bag.dags[sys.argv[1]]
for task in dag.tasks:task.retry_delay=timedelta(seconds=int(sys.argv[4]))
result=dag.test(execution_date=pendulum.parse(sys.argv[2]),run_conf=json.loads(sys.argv[3]))
raise SystemExit(0 if result.state=='success' else 1)
'''


def validate_plan(path):
    plan=json.loads(path.read_text());base=path.parent.resolve()
    if plan.get('version',1)>=2 and hashlib.sha256((base/'compose.json').read_bytes()).hexdigest()!=plan.get('compose_sha256'):
        raise ValueError('Frozen Compose configuration changed')
    if not plan['project'].startswith('aq-legacy-acceptance-'):raise ValueError('Not a legacy acceptance project')
    config=json.loads((base/'compose.json').read_text())
    if config['name']!=plan['project'] or str(base/'compose.json')!=plan['compose']:raise ValueError('Compose/plan identity mismatch')
    for section in ('volumes','networks'):
        for value in config[section].values():
            if not value['name'].startswith(plan['project']+'-'):raise ValueError('Foreign '+section)
    for name,service in config['services'].items():
        if service.get('ports'):raise ValueError('Acceptance must not publish production ports')
        for mount in service.get('volumes',[]):
            if mount['type']!='bind':continue
            target=mount['target'];source=Path(mount['source']).resolve()
            if target=='/var/run/docker.sock':continue
            if not mount.get('read_only'):raise ValueError('Writable bind outside isolated operational volumes')
            if target in ('/opt/spark/work-dir/landing','/opt/spark/work-dir/jobs','/opt/spark/conf','/opt/airflow/dags') and base not in source.parents:
                raise ValueError('Acceptance uses unfrozen production sources/definitions')
    for volume in config['volumes'].values():
        source=volume.get('driver_opts',{}).get('device')
        if source and base not in Path(source).resolve().parents:raise ValueError('Foreign bind volume')
    for relative,digest in plan['source_hashes'].items():
        source=(base/relative).resolve()
        if base not in source.parents or hashlib.sha256(source.read_bytes()).hexdigest()!=digest:
            raise ValueError('Frozen acceptance input/definition changed: '+relative)
    found=set()
    for folder in ('jobs','dags','config','landing','supabase-sync','backend'):
        for source in (base/folder).rglob('*'):
            relative=source.relative_to(base)
            if '__pycache__' in relative.parts or relative.parts[:2]==('supabase-sync','daily'):continue
            if source.is_file():found.add(relative.as_posix())
    if found!=set(plan['source_hashes']):raise ValueError('Frozen acceptance file inventory changed')
    return plan


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--phase',choices=['bootstrap','landing','landing-replay','daily','daily-replay','daily-failure','daily-retry','audit','verify','lease','bronze','parity','cams-correction'],required=True)
    parser.add_argument('--logical-date',help='Explicit ISO clock for a same-DagRun recovery rehearsal with frozen code')
    parser.add_argument('--retry-delay-seconds',type=int,default=1,choices=range(1,61),metavar='1..60')
    args=parser.parse_args();path=args.plan.resolve();plan=validate_plan(path)
    cmd=['docker','compose','-f',plan['compose'],'-p',plan['project']]
    output=ROOT/'reports/legacy-acceptance'/plan['project']/(args.phase+'-'+uuid4().hex[:8])
    output.mkdir(parents=True,exist_ok=False)
    started=time.monotonic();code=1;before=None;after=None;error='interrupted';task_states=None;logical=None;task_image=None;image_id=None
    def run(command,stream):return subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT,check=True)
    def pointer():
        result=subprocess.check_output(cmd+['exec','-T','trino','trino','--output-format','JSON','--execute',
            'SELECT publication_id, snapshots_json FROM iceberg.aq_gold.current'],text=True)
        return [json.loads(line) for line in result.splitlines() if line.startswith('{')]
    try:
        with (output/'execution.log').open('w') as stream:
            if args.phase=='bootstrap':
                run(cmd+['up','-d','--no-build','--wait','--wait-timeout','300'],stream)
                with cli_build_lease(cmd):
                    run(cmd+['exec','-T','-e','AQ_CLI_WRITER_TOKEN','spark-master','/opt/spark/bin/spark-submit','--master','local[1]',
                             '/opt/spark/work-dir/jobs/lakehouse/initialize.py'],stream)
            elif args.phase=='audit':
                run(cmd+['exec','-T','-e','LAKEHOUSE_READ_ONLY_AUDIT=1','-e','PYTHONPATH=/opt/spark/work-dir/jobs/lakehouse','spark-master',
                         '/opt/spark/bin/spark-submit','--master','local[1]',
                         '/opt/spark/work-dir/jobs/lakehouse/legacy_schema_audit.py'],stream)
                stream.flush()
                audits=[json.loads(line.split('AQ_LEGACY_SCHEMA_AUDIT ',1)[1]) for line in (output/'execution.log').read_text().splitlines() if 'AQ_LEGACY_SCHEMA_AUDIT ' in line]
                if len(audits)!=1:raise AssertionError('Missing schema audit result')
                (output/'schema-audit.json').write_text(json.dumps(audits[0],indent=2)+'\n')
                if not audits[0]['ready_for_ingest']:raise AssertionError('Schema/metadata/retention audit has blockers; inspect schema-audit.json')
            elif args.phase=='verify':
                busy=metadata_sql(cmd,"SELECT val FROM variable WHERE key='aq_active_build'; SELECT run_id FROM dag_run WHERE state IN ('running','queued');")
                if busy.strip():raise ValueError('Acceptance writer active during parity check')
                identifier=subprocess.check_output(cmd+['ps','-q','trino'],text=True).strip()
                details=json.loads(subprocess.check_output(['docker','inspect',identifier]))[0]
                address=details['NetworkSettings']['Networks'][plan['project']+'-lakehouse-net']['IPAddress']
                endpoint='http://'+address+':8080'
                run([str(ROOT/'backend/.venv/bin/python'),str(ROOT/'scripts/verify_legacy_api.py'),
                     '--backend-root',str(path.parent/'backend'),'--trino',endpoint,'--output',str(output/'api-parity.json')],stream)
                run([str(ROOT/'backend/.venv/bin/python'),str(ROOT/'scripts/verify_rebuild_science.py'),
                     '--trino',endpoint,'--output',str(output/'science.json')],stream)
            elif args.phase=='lease':
                busy=metadata_sql(cmd,"SELECT val FROM variable WHERE key='aq_active_build'; SELECT run_id FROM dag_run WHERE state IN ('running','queued');")
                if busy.strip():raise ValueError('Existing acceptance writer/DagRun')
                run(cmd+['exec','-T','airflow-scheduler','python',
                         '/opt/airflow/lakehouse-mounts/jobs/lakehouse/tests/legacy_lease_integration.py'],stream)
            elif args.phase=='bronze':
                busy=metadata_sql(cmd,"SELECT val FROM variable WHERE key='aq_active_build'; SELECT run_id FROM dag_run WHERE state IN ('running','queued');")
                if busy.strip():raise ValueError('Existing acceptance writer/DagRun')
                with cli_build_lease(cmd):
                    run(cmd+['exec','-T','-e','AQ_CLI_WRITER_TOKEN','-e','AQ_LEGACY_ACCEPTANCE_PROJECT='+plan['project'],
                             '-e','PYTHONPATH=/opt/spark/work-dir/jobs/lakehouse','spark-master',
                             '/opt/spark/bin/spark-submit','--master','local[1]',
                             '/opt/spark/work-dir/jobs/lakehouse/tests/legacy_bronze_fault_integration.py'],stream)
            elif args.phase in ('parity','cams-correction'):
                application='legacy_landing_equivalence_integration' if args.phase=='parity' else 'legacy_cams_chunk_correction_integration'
                if not (path.parent/'jobs/lakehouse/tests'/(application+'.py')).is_file():
                    raise ValueError('Prepared plan predates this regression; prepare a new plan rather than changing frozen jobs')
                with cli_build_lease(cmd):
                    run(cmd+['exec','-T','-e','AQ_CLI_WRITER_TOKEN','-e','AQ_LEGACY_ACCEPTANCE_PROJECT='+plan['project'],
                             '-e','PYTHONPATH=/opt/spark/work-dir/jobs/lakehouse','spark-master',
                             '/opt/spark/bin/spark-submit','--master','local[1]','--driver-memory','2g',
                             '/opt/spark/work-dir/jobs/lakehouse/tests/'+application+'.py'],stream)
                if args.phase=='cams-correction':
                    stream.flush()
                    marker='LEGACY_CAMS_CHUNK_CORRECTION_PASSED '
                    checks=[json.loads(line.split(marker,1)[1]) for line in (output/'execution.log').read_text().splitlines() if line.startswith(marker)]
                    if len(checks)!=1:raise AssertionError('Missing CAMS chunk/correction evidence')
                    (output/'science.json').write_text(json.dumps(checks[0],indent=2)+'\n')
            else:
                busy=metadata_sql(cmd,"SELECT val FROM variable WHERE key='aq_active_build'; SELECT run_id FROM dag_run WHERE state IN ('running','queued');")
                if busy.strip():raise ValueError('Acceptance writer/DagRun already active; inspect before retry')
                before=pointer()
                daily=args.phase.startswith('daily')
                dag='supabase_daily_to_gold' if daily else 'landing_batch_to_gold'
                conf=dict(plan['daily_conf'] if daily else plan['landing_conf'])
                if args.phase=='daily-failure':conf['fail_before_publication']=True
                clock=datetime.fromisoformat(args.logical_date) if args.logical_date else datetime.now(timezone.utc)
                if clock.tzinfo is None:raise ValueError('Logical date requires a UTC offset')
                logical=clock.astimezone(timezone.utc).isoformat()
                # DockerOperator's list-by-reference lookup does not recognize
                # an image ID. Its deterministic local alias has identical bytes.
                config=json.loads(Path(plan['compose']).read_text())
                task_image,image_id=task_image_alias(config['services']['spark-master']['image'])
                command=cmd+['exec','-T','-e','LAKEHOUSE_SPARK_IMAGE='+task_image,'airflow-scheduler','python','-',dag,logical,json.dumps(conf),str(args.retry_delay_seconds)]
                result=subprocess.run(command,input=DAG_TEST_PROGRAM,text=True,stdout=stream,stderr=subprocess.STDOUT)
                after=pointer()
                task_states=metadata_sql(cmd,"SELECT task_id,map_index,state,try_number FROM task_instance WHERE dag_id='"+dag+"' AND run_id IN (SELECT run_id FROM dag_run WHERE dag_id='"+dag+"' AND execution_date='"+logical+"') ORDER BY task_id,map_index;")
                if args.phase=='daily-failure':
                    stream.flush()
                    if (result.returncode==0 or before!=after or
                            'Injected before Lakehouse pointer activation' not in (output/'execution.log').read_text()):
                        raise AssertionError('Expected pointer failure not proven or publication changed')
                elif result.returncode:raise subprocess.CalledProcessError(result.returncode,command)
                elif len(after)!=1:raise AssertionError('DAG did not produce one active publication')
                if metadata_sql(cmd,"SELECT val FROM variable WHERE key='aq_active_build';").strip():
                    raise AssertionError('DAG did not release its own writer lease')
                if args.phase.endswith('-replay') and before and before[0]['snapshots_json']!=after[0]['snapshots_json']:
                    # input_file/audit snapshots may grow across a new DagRun;
                    # require stable scientific data pins, allowing audit history.
                    old=json.loads(before[0]['snapshots_json']);new=json.loads(after[0]['snapshots_json'])
                    changed=[name for name in old if old[name]!=new[name] and not name.endswith(('.input_file','.change_event'))]
                    if changed:raise AssertionError('Replay rewrote scientific data pins: '+str(changed))
            code=0
    except Exception as exc:
        error=str(exc)
        print(error,file=sys.stderr)
    else:error=None
    finally:
        evidence=dict(phase=args.phase,status='PASS' if code==0 else 'FAIL',error=error,
                      elapsed_seconds=time.monotonic()-started,project=plan['project'],before=before,after=after,
                      logical_date=logical,task_states=task_states,
                      task_image_alias=task_image,task_image_id=image_id,test_retry_delay_seconds=args.retry_delay_seconds,
                      source_plan=str(path),production_modified=False,retained=True)
        (output/'result.json').write_text(json.dumps(evidence,indent=2)+'\n')
        (output/'report.md').write_text('# Legacy acceptance\n\n'+
            f"Phase: `{args.phase}`. Result: **{evidence['status']}**. Elapsed: {evidence['elapsed_seconds']:.1f} seconds.\n\n"+
            'Evidence: [result](result.json), [execution log](execution.log).\n\n'+
            'All acceptance volumes and artifacts are retained. This individual phase does not certify the complete acceptance matrix.\n')
        print(str(output/'report.md'))
    return code


if __name__=='__main__':raise SystemExit(main())
