"""Actual PostgreSQL/Docker lease gates, only in a prepared legacy clean room.

Retains its test DagRuns and stopped writer-marker container. It never runs a
Spark job or modifies a production lease. Failure leaves evidence for review.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import sys
import time
import hashlib
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

network=os.environ.get('LAKEHOUSE_DOCKER_NETWORK','')
if not network.startswith('aq-legacy-acceptance-'):raise ValueError('Lease integration requires the dedicated legacy acceptance network')
sys.path.insert(0,'/opt/airflow/dags')
from airflow import DAG
from airflow.models import Variable,DagRun,TaskInstance
from airflow.operators.empty import EmptyOperator
from airflow.utils import timezone
from airflow.utils.session import create_session
from airflow.utils.state import DagRunState
from airflow.utils.types import DagRunType
from lakehouse_workflows import acquire_build_lease,release_build_lease
import docker

with create_session() as session:
    if session.query(Variable).filter(Variable.key=='aq_active_build').one_or_none():raise ValueError('Existing acceptance lease; do not interfere')
owners=[]
for suffix in ('a','b'):
    dag_id='aq_lease_check_'+uuid4().hex+'_'+suffix
    now=timezone.utcnow()
    with DAG(dag_id=dag_id,start_date=now,schedule=None) as dag:
        EmptyOperator(task_id='writer')
        EmptyOperator(task_id='release')
    run=dag.create_dagrun(run_id='manual__'+uuid4().hex,execution_date=now,
        data_interval=(now,now),state=DagRunState.RUNNING,run_type=DagRunType.MANUAL,conf={})
    owners.append(dict(dag_run=SimpleNamespace(dag_id=dag_id,run_id=run.run_id),ti=SimpleNamespace(task_id='release')))


def task_state(owner,state):
    with create_session() as session:
        session.query(TaskInstance).filter(TaskInstance.dag_id==owner['dag_run'].dag_id,
            TaskInstance.run_id==owner['dag_run'].run_id,TaskInstance.task_id=='writer').update({'state':state})


def run_state(owner,state):
    with create_session() as session:
        session.query(DagRun).filter(DagRun.dag_id==owner['dag_run'].dag_id,
            DagRun.run_id==owner['dag_run'].run_id).update({'state':state})


with ThreadPoolExecutor(max_workers=2) as pool:
    results=list(pool.map(lambda context:acquire_build_lease(**context),owners))
assert sum(results)==1,results
winner=owners[results.index(True)];other=owners[results.index(False)]
task_state(winner,'queued')
try:release_build_lease(**winner)
except RuntimeError as exc:assert 'tasks are still active' in str(exc)
else:raise AssertionError('Released lease before queued writer')
run_state(winner,'failed')
for state in ('queued','running','scheduled','up_for_retry','up_for_reschedule','restarting','deferred'):
    task_state(winner,state)
    assert acquire_build_lease(**other) is False,state
task_state(winner,'failed')

client=docker.DockerClient(base_url=os.environ['DOCKER_HOST'],version='1.45')
marker=client.containers.run(os.environ['LAKEHOUSE_SPARK_IMAGE'],entrypoint=['/bin/sleep'],command=['30'],
    name='aq-legacy-writer-marker-'+uuid4().hex,labels={'aq.lakehouse.writer':'true','aq.acceptance':'lease'},
    network=network,detach=True)
try:
    assert acquire_build_lease(**other) is False,'Stale owner reclaimed while Docker writer still running'
    try:release_build_lease(**winner)
    except RuntimeError as exc:assert 'writer is still running' in str(exc)
    else:raise AssertionError('Released live writer')
finally:marker.stop(timeout=2)

fence_volume=os.getenv('LAKEHOUSE_WRITER_LOCK_VOLUME')
if fence_volume:
    from docker.types import Mount
    owner=dict(dag_id=winner['dag_run'].dag_id,run_id=winner['dag_run'].run_id)
    token=hashlib.sha256((owner['dag_id']+'|'+owner['run_id']).encode()).hexdigest()
    program="import sys,time; sys.path.insert(0,'/opt/spark/work-dir/jobs/lakehouse'); from writer_fence import acquire; acquire('/opt/spark/work-dir/locks',sys.argv[1]); print('FENCE_HELD',flush=True); time.sleep(60)"
    holder=client.containers.run(os.environ['LAKEHOUSE_SPARK_IMAGE'],entrypoint=['python3','-c',program],
        command=[token],network=network,detach=True,labels={'aq.lakehouse.writer':'true','aq.acceptance':'lease'},
        mounts=[Mount('/opt/spark/work-dir/jobs',os.environ['LAKEHOUSE_VOLUME_PREFIX']+'-spark-jobs',type='volume',read_only=True),
                Mount('/opt/spark/work-dir/locks',fence_volume,type='volume')])
    try:
        for _ in range(100):
            if b'FENCE_HELD' in holder.logs():break
            time.sleep(.1)
        else:raise AssertionError('Fence holder failed to start')
        # Model the Docker-inventory race: PostgreSQL must retain the old
        # owner even when inventory missed the process that holds flock.
        with patch('lakehouse_workflows.running_spark_writers',return_value=False):
            assert acquire_build_lease(**other) is False
        assert Variable.get('aq_active_build',deserialize_json=True)==owner
    finally:holder.stop(timeout=2)

with patch('urllib.request.urlopen',side_effect=OSError('injected proxy outage')):
    try:release_build_lease(**winner)
    except OSError:pass
    else:raise AssertionError('Proxy outage released lease')
    try:acquire_build_lease(**other)
    except OSError:pass
    else:raise AssertionError('Proxy outage reclaimed lease')
assert acquire_build_lease(**other) is True
if fence_volume:
    stale=client.containers.run(os.environ['LAKEHOUSE_SPARK_IMAGE'],entrypoint=['python3','-c',program],
        command=[token],network=network,detach=True,labels={'aq.acceptance':'lease-stale'},
        mounts=[Mount('/opt/spark/work-dir/jobs',os.environ['LAKEHOUSE_VOLUME_PREFIX']+'-spark-jobs',type='volume',read_only=True),
                Mount('/opt/spark/work-dir/locks',fence_volume,type='volume')])
    assert stale.wait(timeout=20)['StatusCode']!=0
    assert b'Stale or revoked writer lease' in stale.logs()
release_build_lease(**other)
with create_session() as session:
    assert session.query(Variable).filter(Variable.key=='aq_active_build').one_or_none() is None
for owner in owners:run_state(owner,'success')
print('LEGACY_LEASE_INTEGRATION_PASSED '+json.dumps(dict(simultaneous_contenders=2,one_winner=True,
    active_task_states_checked=7,live_docker_writer_blocked=True,proxy_outage_retained=True,
    kernel_fence_busy_preserved_owner=bool(fence_volume),stale_driver_rejected=bool(fence_volume),
    stopped_marker_container=marker.id,retained_test_runs=True)),flush=True)
