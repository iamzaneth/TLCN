#!/usr/bin/env python3
"""Explicit local bootstrap operations. Never resets or deletes Docker volumes."""
from contextlib import contextmanager
import uuid
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import hashlib

ROOT = Path(__file__).resolve().parents[1]


def call(args, capture=False):
    return subprocess.run(args, cwd=ROOT, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def compose(config, project):
    return ['docker', 'compose', '-f', str(config), '-p', project]


def provider_replay_args(args,checkpoint=None):
    """Use retained API history only when the active source contract has it."""
    args=list(args)
    selected=args[args.index('--sources')+1] if '--sources' in args else next((v.split('=',1)[1] for v in args if v.startswith('--sources=')), '')
    if 'providers' not in selected.split(',') or any(v=='--provider-root' or v.startswith('--provider-root=') for v in args):return args
    from verify_landing_sources import CHECKPOINT
    path=checkpoint or CHECKPOINT
    source=json.loads(path.read_text())
    if source.get('providers',{}).get('status')=='not_retained':
        raise ValueError('No retained API history: collect finalized WAQI/Ninjas runs with supabase_daily_to_gold or provide an explicit verified --provider-root')
    relative=Path(source['providers']['root'])
    if source.get('kind')!='landing_source_checkpoint' or relative.is_absolute() or '..' in relative.parts:
        raise ValueError('Invalid sealed Landing provider root')
    return args+['--provider-root',str(Path('/opt/spark/work-dir/landing')/relative)]


def resolved(cmd):
    # Never print resolved configuration: it contains credentials.
    return json.loads(call(cmd + ['config', '--format', 'json'], True))


def check_config(config, project):
    if config.get('name') != project:
        raise ValueError('Unexpected Compose project identity')
    required = ['POSTGRES_USER', 'POSTGRES_PASSWORD', 'POSTGRES_DB']
    env = config['services']['postgres']['environment']
    missing = [key for key in required if not env.get(key)]
    env = config['services']['minio']['environment']
    missing += [key for key in ('MINIO_ROOT_USER', 'MINIO_ROOT_PASSWORD') if not env.get(key)]
    admin=config['services']['airflow-init']['environment']
    missing += [key for key in ('AIRFLOW_ADMIN_USER','AIRFLOW_ADMIN_PASSWORD','AIRFLOW_ADMIN_EMAIL') if not admin.get(key)]
    if missing:
        raise ValueError('Missing required configuration: ' + ', '.join(missing))


def preflight(cmd, config, project):
    check_config(config, project)
    call(['docker', 'info', '--format', '{{.ServerVersion}}'])
    call(['docker', 'compose', 'version'])
    if shutil.disk_usage(ROOT).free < 15 * 1024**3:
        raise ValueError('At least 15 GiB free disk required for bounded rebuild; full history requires separate sizing')
    for volume in config.get('volumes', {}).values():
        device=volume.get('driver_opts', {}).get('device')
        if device and (not Path(device).is_dir() or not os.access(device,os.R_OK|os.X_OK)):
            raise ValueError('Missing/unreadable bind-volume directory: '+device)
    landing=ROOT/'data/landing'
    for relative in ('CAMS/EAC4','waqi/historical','climate_trace/climate_trace_vietnam','reference/vietnamese-provinces-database'):
        source=landing/relative
        files=[f for f in source.rglob('*') if f.is_file()] if source.is_dir() else []
        if not files:raise ValueError('Missing external source directory/files: '+str(source))
        if any(not os.access(f,os.R_OK) for f in files):raise ValueError('Unreadable source file under '+str(source))
    for service_name, service in config['services'].items():
        for mount in service.get('volumes', []):
            if mount['type'] == 'bind':
                path = Path(mount['source'])
                if not path.exists() or not os.access(path, os.R_OK):
                    raise ValueError('Missing/unreadable bind mount: ' + str(path))
        for port in service.get('ports', []):
            # Running project services legitimately own their declared ports.
            if call(cmd + ['ps', '-q', service_name], True).strip():
                break
            with socket.socket() as probe:
                try:
                    probe.bind((port.get('host_ip', '127.0.0.1'), int(port['published'])))
                except OSError as exc:
                    raise ValueError('Port unavailable: ' + str(port['published'])) from exc
    print(json.dumps(dict(status='infrastructure_preflight_passed', project=project,
                         source_of_truth='data/landing',
                         source_verification='scripts/verify_landing_sources.py; no separate Bronze backup required',
                         supabase='remote_state_unchanged; credentials_required_for_cloud_sync')))


def prepare_cleanroom(output, base):
    project = 'aq-cleanroom-' + output.name.lower()
    if not all(c.isalnum() or c == '-' for c in project):
        raise ValueError('Use an alphanumeric/hyphen output directory name')
    if output.exists():
        raise ValueError('Clean-room directory must not already exist; never reuse an unverified checkpoint')
    config = resolved(compose(base, project))
    config['name'] = project
    for key, network in config['networks'].items():
        network['name'] = project + '-' + key
    for key, volume in config['volumes'].items():
        volume['name'] = project + '-' + key
    # Sources and executable definitions are read-only. Operational files are isolated.
    output.mkdir(parents=True, mode=0o700)
    frozen = output / 'supabase-sync'
    shutil.copytree(ROOT / 'data/supabase-sync', frozen)
    (frozen / 'daily').mkdir(exist_ok=True)
    for key, volume in config['volumes'].items():
        if 'driver_opts' in volume and ('supabase' in key or key == 'airflow-provider-staging'):
            volume['driver_opts']['device'] = str(frozen / 'daily' if key == 'airflow-provider-staging' else frozen)
    for name, service in config['services'].items():
        service.pop('ports', None)  # host access uses compose exec; no port collisions
        service['restart'] = 'no'
        env = service.get('environment', {})
        if name.startswith('airflow'):
            env['LAKEHOUSE_DOCKER_NETWORK'] = project + '-lakehouse-net'
            env['LAKEHOUSE_VOLUME_PREFIX'] = project + '-airflow'
            env['LAKEHOUSE_WRITER_LOCK_VOLUME'] = config['volumes']['airflow-writer-lock']['name']
        for mount in service.get('volumes', []):
            if mount['type'] != 'bind':
                continue
            source = mount['source']
            if source.startswith(str(ROOT / 'data/supabase-sync')):
                mount['source'] = str(frozen / Path(source).relative_to(ROOT / 'data/supabase-sync'))
            elif source.startswith(str(ROOT / 'airflow')):
                if mount['target'] == '/opt/airflow/dags':
                    mount['read_only'] = True
                else:
                    key = 'isolated-' + Path(source).name
                    config['volumes'][key] = {'name': project + '-' + key}
                    mount.clear()
                    mount.update(type='volume', source=key, target='/opt/airflow/' + key.removeprefix('isolated-'))
            elif source != '/var/run/docker.sock':
                mount['read_only'] = True
    target = output / 'compose.json'
    descriptor=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(descriptor,'w') as stream:json.dump(config,stream,indent=2)
    print(json.dumps(dict(project=project, compose=str(target), warning='contains credentials; do not commit',
                         teardown='Manual isolated-project teardown only after evidence capture')))


def metadata_sql(cmd, sql):
    result=subprocess.run(cmd+['exec','-T','postgres','sh','-c',
        'exec psql -v ON_ERROR_STOP=1 -At -U "$POSTGRES_USER" -d "$POSTGRES_DB"'],
        input=sql,text=True,cwd=ROOT,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    return result.stdout


@contextmanager
def cli_build_lease(cmd):
    # Use the same locked pool row and Variable as both DAGs. A crashed CLI
    # lease is intentionally retained until ownership has been investigated.
    owner=dict(dag_id='__lakehouse_cli__',run_id=uuid.uuid4().hex)
    payload=json.dumps(owner,sort_keys=True)
    locked="BEGIN; SELECT pool FROM slot_pool WHERE pool='iceberg_writer' FOR UPDATE; "
    sql=locked+"INSERT INTO variable(key,val,is_encrypted) SELECT 'aq_active_build','"+payload+"',false WHERE NOT EXISTS (SELECT 1 FROM variable WHERE key='aq_active_build'); SELECT val FROM variable WHERE key='aq_active_build'; COMMIT;"
    records=[json.loads(line) for line in metadata_sql(cmd,sql).splitlines() if line.startswith('{')]
    if records!=[owner]:raise ValueError('Another whole-build writer owns aq_active_build; inspect ownership before retry')
    fence="import json,sys; sys.path.insert(0,'/opt/airflow/dags'); from lakehouse_workflows import update_writer_fence; assert update_writer_fence(json.loads(sys.argv[1]),sys.argv[2]), 'Driver still holds writer fence; lease retained'"
    subprocess.run(cmd+['exec','-T','airflow-scheduler','python','-c',fence,payload,'claim'],cwd=ROOT,check=True)
    old_token=os.environ.get('AQ_CLI_WRITER_TOKEN')
    os.environ['AQ_CLI_WRITER_TOKEN']=hashlib.sha256((owner['dag_id']+'|'+owner['run_id']).encode()).hexdigest()
    print('AQ_CLI_BUILD_LEASE '+json.dumps(owner,sort_keys=True),flush=True)
    try:
        yield owner
    finally:
        # Docker exec can disconnect while its Spark process keeps running in
        # master/worker. Prove it has stopped before releasing a CLI-owned lease.
        probe="import sys; sys.path.insert(0,'/opt/airflow/dags'); from lakehouse_workflows import running_spark_writers; assert not running_spark_writers(), 'Spark writer still running; CLI lease retained'"
        try:
            subprocess.run(cmd+['exec','-T','airflow-scheduler','python','-c',probe],cwd=ROOT,check=True)
            subprocess.run(cmd+['exec','-T','airflow-scheduler','python','-c',fence,payload,'revoke'],cwd=ROOT,check=True)
            metadata_sql(cmd,locked+"DELETE FROM variable WHERE key='aq_active_build' AND val='"+payload+"'; COMMIT;")
        finally:
            if old_token is None:os.environ.pop('AQ_CLI_WRITER_TOKEN',None)
            else:os.environ['AQ_CLI_WRITER_TOKEN']=old_token


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['preflight', 'bootstrap', 'status', 'prepare-cleanroom', 'process', 'verify'])
    p.add_argument('--compose', type=Path, default=ROOT / 'docker-compose.yml')
    p.add_argument('--project', default='air-quality-lakehouse')
    p.add_argument('--output', type=Path)
    args, job_args = p.parse_known_args()
    if job_args and args.action != 'process':
        p.error('Unexpected arguments: ' + ' '.join(job_args))
    if args.action == 'prepare-cleanroom':
        if not args.output:
            p.error('--output is required')
        prepare_cleanroom(args.output.resolve(), args.compose.resolve())
        return
    cmd = compose(args.compose.resolve(), args.project)
    config = resolved(cmd)
    check_config(config, args.project)
    if args.action == 'preflight':
        preflight(cmd, config, args.project)
    elif args.action == 'bootstrap':
        preflight(cmd, config, args.project)
        call(cmd + ['up', '-d', '--build', '--wait', '--wait-timeout', '300'])
        with cli_build_lease(cmd):
            call(cmd + ['exec', '-T', '-e','AQ_CLI_WRITER_TOKEN','spark-master', '/opt/spark/bin/spark-submit', '--master', 'local[1]',
                        '/opt/spark/work-dir/jobs/lakehouse/initialize.py'])
        call(cmd + ['exec', '-T', 'trino', 'trino', '--execute', 'SHOW TABLES FROM iceberg.aq_gold'])
        errors=json.loads(call(cmd + ['exec', '-T', 'airflow-scheduler', 'airflow', 'dags', 'list-import-errors','--output','json'],True))
        if errors:raise ValueError('Airflow DAG import failures; inspect list-import-errors')
        dags=json.loads(call(cmd + ['exec','-T','airflow-scheduler','airflow','dags','list','--output','json'],True))
        if {d['dag_id'] for d in dags}!={'landing_batch_to_gold','supabase_daily_to_gold'}:
            raise ValueError('Unexpected official historical DAG inventory')
    elif args.action == 'status':
        call(cmd + ['ps', '--all', '--format', 'json'])
    else:
        extra = job_args
        if extra[:1] == ['--']:
            extra = extra[1:]
        if args.action == 'process' and not extra:
            raise ValueError('Explicit bounded source arguments required; no automatic historical backfill')
        if args.action=='process':extra=provider_replay_args(extra)
        command=cmd + ['exec', '-T', '-e','LAKEHOUSE_READ_ONLY_AUDIT=1' if args.action=='verify' else 'AQ_CLI_WRITER_TOKEN','spark-master', '/opt/spark/bin/spark-submit', '--master', 'local[1]',
                    '--driver-memory', '2g', '/opt/spark/work-dir/jobs/lakehouse/'+('verify.py' if args.action=='verify' else 'run.py')]
        if args.action=='verify':call(command)
        else:
            with cli_build_lease(cmd) as owner:
                call(command[:-1]+['--conf','spark.lakehouse.cli_lease_id='+owner['run_id']]+command[-1:]+extra)

if __name__ == '__main__':
    try:
        main()
    except (ValueError, subprocess.CalledProcessError) as exc:
        print('LAKEHOUSE_FAILED: ' + str(exc), file=sys.stderr)
        sys.exit(1)
