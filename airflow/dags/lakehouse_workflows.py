"""Shared two-DAG planning; no DAG registration or cloud writes."""
from datetime import date,timedelta
import hashlib
import json
import os
from pathlib import Path
import sys
import re
from lakehouse_airflow import spark_command
from lakehouse_config import resolve_supabase_daily_window

APP='/opt/spark/work-dir/jobs/lakehouse/run.py'
FROZEN_MOUNTS={
    Path('/opt/spark/work-dir/landing'):Path('/opt/airflow/lakehouse-mounts/landing'),
    Path('/opt/spark/work-dir/supabase-sync'):Path('/opt/airflow/lakehouse-mounts/supabase-sync'),
}
ACTIVE_TASK_STATES=['running','queued','scheduled','up_for_retry','up_for_reschedule','restarting','deferred','sensing']


def update_writer_fence(owner,operation):
    volume=os.getenv('LAKEHOUSE_WRITER_LOCK_VOLUME')
    if not volume:return True  # Old prepared plans retain their original behavior.
    import docker
    from docker.types import Mount
    token=hashlib.sha256((owner['dag_id']+'|'+owner['run_id']).encode()).hexdigest()
    prefix=os.getenv('LAKEHOUSE_VOLUME_PREFIX','air-quality-airflow')
    program="import sys; sys.path.insert(0,'/opt/spark/work-dir/jobs/lakehouse'); from writer_fence import control; print(control('/opt/spark/work-dir/locks',sys.argv[1],sys.argv[2]))"
    client=docker.DockerClient(base_url=os.getenv('DOCKER_HOST','tcp://docker-proxy:2375'),version='1.45')
    try:
        result=client.containers.run(os.getenv('LAKEHOUSE_SPARK_IMAGE','air-quality-spark:3.5.4-iceberg-1.7.1'),
            entrypoint=['python3','-c',program],command=[operation,token],user='0:0',remove=True,
            network_mode=os.getenv('LAKEHOUSE_DOCKER_NETWORK','lakehouse-net'),
            mounts=[Mount('/opt/spark/work-dir/jobs',prefix+'-spark-jobs',type='volume',read_only=True),
                    Mount('/opt/spark/work-dir/locks',volume,type='volume')])
    finally:client.close()
    status=result.decode().strip()
    if status=='BUSY':return False
    if status!='OK':raise RuntimeError('Writer-fence owner mismatch; lease retained')
    return True

def frozen_mount(path):
    requested=Path(path)
    if requested.is_absolute() and '..' not in requested.parts:
        for base,mount in FROZEN_MOUNTS.items():
            if base in requested.parents:return base,mount
    raise ValueError('Frozen staging must be below a read-only Landing or Supabase staging mount')

def build_id(context):return hashlib.sha256((context['dag_run'].dag_id+'|'+context['dag_run'].run_id).encode()).hexdigest()
def command(args):return spark_command(application=APP,application_args=args,driver_memory='2g')

def activation_command(conf,token):
    publish=conf.get('publish_gold',True)
    if type(publish) is not bool:raise ValueError('publish_gold must be boolean')
    failure=conf.get('fail_before_publication',False)
    if type(failure) is not bool:raise ValueError('fail_before_publication must be boolean')
    return command(['--activate-build',token]+([] if publish else ['--validate-only'])+(['--fail-before-pointer'] if failure else []))


def running_spark_writers():
    """Fail closed unless Docker confirms all task Spark writers have stopped."""
    from urllib.request import urlopen
    with urlopen('http://docker-proxy:2375/v1.45/containers/json',timeout=5) as response:
        containers=json.load(response)
    if not isinstance(containers,list):raise ValueError('Invalid Docker container inventory')
    image=os.getenv('LAKEHOUSE_SPARK_IMAGE','air-quality-spark:3.5.4-iceberg-1.7.1')
    for container in containers:
        labels=container.get('Labels') or {}
        if labels.get('aq.lakehouse.writer')=='true':return True
        # Older task containers have no label. Compose master/worker services
        # are long-lived infrastructure, not DockerOperator Spark writers.
        if container.get('Image')==image and labels.get('com.docker.compose.service') not in ('spark-master','spark-worker'):
            return True
        if labels.get('com.docker.compose.service') in ('spark-master','spark-worker'):
            identifier=container.get('Id','')
            if not re.fullmatch('[a-f0-9]{12,64}',identifier):raise ValueError('Invalid Spark infrastructure container identity')
            with urlopen('http://docker-proxy:2375/v1.45/containers/'+identifier+'/top',timeout=5) as response:
                processes=json.load(response)
            titles=processes.get('Titles',[])
            columns=[i for i,name in enumerate(titles) if name.upper() in ('CMD','COMMAND')]
            if len(columns)!=1 or not isinstance(processes.get('Processes'),list):raise ValueError('Invalid Spark process inventory')
            for process in processes['Processes']:
                command=process[columns[0]]
                if any(marker in command for marker in ('org.apache.spark.deploy.SparkSubmit','spark-submit','pyspark-shell','org.apache.spark.executor.CoarseGrainedExecutorBackend')):
                    return True
    return False


def acquire_build_lease(**context):
    """Serialize complete builds across both DAGs, not just individual MERGEs."""
    from airflow.models import Variable,Pool,DagRun,TaskInstance
    from airflow.utils.session import create_session
    owner=dict(dag_id=context['dag_run'].dag_id,run_id=context['dag_run'].run_id)
    with create_session() as session:
        session.query(Pool).filter(Pool.pool=='iceberg_writer').with_for_update().one()
        lock=session.query(Variable).filter(Variable.key=='aq_active_build').one_or_none()
        if lock:
            previous=json.loads(lock.get_val())
            if previous!=owner:
                previous_run=session.query(DagRun).filter(DagRun.dag_id==previous.get('dag_id'),DagRun.run_id==previous.get('run_id')).one_or_none()
                if previous_run is None or previous_run.state not in ('success','failed'):return False
                active=session.query(TaskInstance).filter(TaskInstance.dag_id==previous.get('dag_id'),TaskInstance.run_id==previous.get('run_id'),
                    TaskInstance.state.in_(ACTIVE_TASK_STATES)).count()
                if active or running_spark_writers():return False
        if not update_writer_fence(owner,'claim'):return False
        Variable.set('aq_active_build',owner,serialize_json=True,session=session)
    return True

def release_build_lease(**context):
    from airflow.models import Variable,Pool,TaskInstance
    from airflow.utils.session import create_session
    owner=dict(dag_id=context['dag_run'].dag_id,run_id=context['dag_run'].run_id)
    with create_session() as session:
        session.query(Pool).filter(Pool.pool=='iceberg_writer').with_for_update().one()
        lock=session.query(Variable).filter(Variable.key=='aq_active_build').one_or_none()
        if lock and json.loads(lock.get_val())==owner:
            current_task=context.get('ti') or context.get('task_instance')
            if current_task is None:raise ValueError('Lease release requires the current task identity')
            active=session.query(TaskInstance).filter(TaskInstance.dag_id==owner['dag_id'],TaskInstance.run_id==owner['run_id'],
                TaskInstance.task_id!=current_task.task_id,TaskInstance.state.in_(ACTIVE_TASK_STATES)).count()
            if active:raise RuntimeError('Other build tasks are still active; build lease retained')
            if running_spark_writers():raise RuntimeError('Spark writer is still running; build lease retained')
            if not update_writer_fence(owner,'revoke'):raise RuntimeError('Driver still holds writer fence; lease retained')
            session.delete(lock)

def cams_window(conf,nested):
    """Resolve a month, year, or explicit [start, end) local-date window."""
    conf={k:(None if k in ('start_date','end_date') and v=='' else v) for k,v in conf.items()}
    kind=conf.get('period_type','date_range')
    if kind not in ('date_range','month','year'):raise ValueError('Invalid CAMS period type')
    year=conf.get('year');month=conf.get('month')
    explicit=any(conf.get(k) is not None or nested.get(k) is not None for k in ('start_date','end_date'))
    if kind in ('month','year'):
        if explicit:raise ValueError('Choose either month/year or explicit dates')
        if type(year) is not int or not 1<=year<=9998:raise ValueError('CAMS year must be an integer in 1..9998')
        if kind=='year':
            if month is not None:raise ValueError('Month must be empty when selecting a year')
            return date(year,1,1),date(year+1,1,1)
        if type(month) is not int or not 1<=month<=12:raise ValueError('CAMS month must be an integer in 1..12')
        return date(year,month,1),date(year+1,1,1) if month==12 else date(year,month+1,1)
    if year is not None or month is not None:raise ValueError('date_range requires empty year and month; choose month or year to use those fields')
    for values in (conf,nested):
        if (values.get('start_date') is None)!=(values.get('end_date') is None):raise ValueError('Both bounded source dates are required')
    start=conf.get('start_date') or nested.get('start_date') or '2003-01-01'
    end=conf.get('end_date') or nested.get('end_date') or '2026-01-02'
    if not isinstance(start,str) or not isinstance(end,str):raise ValueError('CAMS dates must be ISO strings')
    try:return date.fromisoformat(start),date.fromisoformat(end)
    except ValueError as exc:raise ValueError('Invalid CAMS ISO date') from exc

def landing_plan(conf,token):
    conf=conf or {}
    if set(conf)-{'sources','mode','start_date','end_date','chunk_days','gold','publish_gold','period_type','year','month','legacy_silver'}:raise ValueError('Unsupported Landing configuration option')
    legacy=conf.get('legacy_silver',False)
    if type(legacy) is not bool:raise ValueError('legacy_silver must be boolean')
    nested=conf.get('gold',{})
    allowed_gold={'start_date','end_date','chunk_days'} | ({'dataset_id','allow_validation'} if legacy else set())
    if not isinstance(nested,dict) or set(nested)-allowed_gold:raise ValueError('Unsupported bounded Gold configuration option')
    if legacy and nested.get('dataset_id','5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f')!='5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f':raise ValueError('Unsupported legacy CAMS dataset identity')
    if legacy and nested.get('allow_validation',False) is not False:raise ValueError('CAMS validation dataset is not supported by this DAG')
    sources=conf.get('sources',['geography','waqi','emissions','cams'])
    if conf.get('mode')=='verify-publication':
        return dict(build_id=token,static=command(['--publication-rehearsal']),static_bronze=[],static_silver=[],bronze_windows=[],silver_windows=[],all_bronze=[],all_silver=[],windows=[],activate=command(['--verify-current']))
    if not isinstance(sources,list) or not sources or any(s not in ('geography','waqi','emissions','cams') for s in sources):raise ValueError('Invalid Landing source selection')
    mode=conf.get('mode','incremental')
    if mode not in ('full','incremental'):raise ValueError('mode must be full/incremental')
    static=[s for s in sources if s!='cams']
    static=static or ['geography']
    staged_static=(['reference_admin'] if legacy and 'geography' in static else [])+static
    static_bronze=[command(['--sources',kind,'--mode',mode,'--build-id',token,'--static-phase','bronze']) for kind in staged_static]
    static_silver=[command(['--sources',kind,'--mode',mode,'--build-id',token,'--static-phase','silver']) for kind in staged_static]
    initial=command(['--sources',','.join(static),'--mode',mode,'--build-id',token,'--static-phase','gold'])
    windows=[];bronze_windows=[];silver_windows=[]
    if 'cams' in sources:
        nested_gold=conf.get('gold',{})
        start,end=cams_window(conf,nested_gold)
        chunk=conf.get('chunk_days',nested_gold.get('chunk_days',14))
        if start>=end or type(chunk) is not int or not 1<=chunk<=31:raise ValueError('Invalid bounded CAMS scope')
        bronze_windows=[command(['--sources','cams','--start',str(start),'--end',str(end),'--mode',mode,'--build-id',token,'--cams-phase','bronze'])]
        silver_windows=[command(['--sources','cams','--start',str(start),'--end',str(end),'--mode',mode,'--build-id',token,'--cams-phase','silver'])]
        while start<end:
            stop=min(end,start+timedelta(days=chunk))
            windows.append(command(['--sources','cams','--start',str(start),'--end',str(stop),'--mode',mode,'--build-id',token]));start=stop
        if len(windows)>1024:raise ValueError('Split backfill into at most 1024 chunks')
    windows=[c+['--cams-phase','gold'] for c in windows]
    if legacy:
        for c in [initial]+static_bronze+static_silver+bronze_windows+silver_windows+windows:c.append('--legacy-silver')
    expected=[s+':full_snapshot' for s in static]
    expected += [s+'-bronze:full_snapshot' for s in staged_static]
    expected += [s+'-silver:full_snapshot' for s in staged_static]
    expected += ['cams-bronze:'+c[c.index('--start')+1]+'/'+c[c.index('--end')+1] for c in bronze_windows]
    expected += ['cams-silver:'+c[c.index('--start')+1]+'/'+c[c.index('--end')+1] for c in silver_windows]
    expected += ['cams:'+c[c.index('--start')+1]+'/'+c[c.index('--end')+1] for c in windows]
    for c in [initial]+static_bronze+static_silver+bronze_windows+silver_windows+windows:c.extend(['--required-scopes',json.dumps(sorted(expected))])
    bronze_by_source=dict(zip(staged_static,static_bronze));silver_by_source=dict(zip(staged_static,static_silver))
    if bronze_windows:bronze_by_source['cams']=bronze_windows[0];silver_by_source['cams']=silver_windows[0]
    return dict(build_id=token,publish_gold=conf.get('publish_gold',True),static=initial,static_bronze=static_bronze,static_silver=static_silver,bronze_windows=bronze_windows,silver_windows=silver_windows,all_bronze=static_bronze+bronze_windows,all_silver=static_silver+silver_windows,bronze_by_source=bronze_by_source,silver_by_source=silver_by_source,windows=windows,activate=activation_command(conf,token))

def resolve_landing(defaults=None, **context):
    supplied=dict(context['dag_run'].conf or {})
    conf=dict(defaults or {})
    if 'gold' in supplied and not isinstance(supplied['gold'],dict):raise ValueError('gold must be an object')
    gold=dict(conf.get('gold',{}));gold.update(supplied.get('gold',{}))
    conf.update(supplied)
    if gold:conf['gold']=gold
    if 'legacy_silver' in conf and conf['legacy_silver'] is not True:raise ValueError('This DAG requires legacy Silver')
    if 'sources' in conf and (not isinstance(conf['sources'],list) or len(conf['sources'])!=4 or set(conf['sources'])!={'geography','waqi','emissions','cams'}):raise ValueError('This DAG runs all Landing sources')
    if conf.get('mode')=='verify-publication':raise ValueError('Use the publication verification workflow for verification')
    conf['legacy_silver']=True
    return landing_plan(conf,build_id(context))

def select_plan_list(task_id,key,**context):return context['ti'].xcom_pull(task_ids=task_id)[key]

def resolve_daily(**context):
    conf=context['dag_run'].conf or {}
    if set(conf)-{'business_date','reconcile_days','sources','mode','staged_root','publish_gold','fail_before_publication'}:raise ValueError('Unsupported daily configuration option')
    window=resolve_supabase_daily_window(context['data_interval_end'],conf)
    business=date.fromisoformat(window['business_date'])
    lookback=conf.get('reconcile_days',7 if business.weekday()==0 else 1)
    if type(lookback) is not int or not 1<=lookback<=7:raise ValueError('reconcile_days must be 1..7')
    sources=conf.get('sources',['waqi','api_ninjas'])
    if not isinstance(sources,list) or not sources or any(s not in ('waqi','api_ninjas') for s in sources):raise ValueError('Invalid provider source selection')
    end=date.fromisoformat(window['end_date']);token=build_id(context)
    mode=conf.get('mode','incremental')
    if mode not in ('full','incremental'):raise ValueError('mode must be full/incremental')
    first=date.fromisoformat(os.getenv('AIRFLOW_SUPABASE_START_DATE','2026-11-05'))
    work=[]
    for delta in range(lookback,0,-1):
        start=end-timedelta(days=delta)
        if not conf.get('business_date') and start<first:continue
        for source in sources:work.append(dict(source=source,start=str(start),end=str(start+timedelta(days=1)),token=token,mode=mode))
    expected=['geography:full_snapshot','reference_admin-bronze:full_snapshot','geography-bronze:full_snapshot',
              'reference_admin-silver:full_snapshot','geography-silver:full_snapshot']
    expected+=['providers:'+w['start']+'/'+w['end']+':'+w['source'] for w in work]
    for w in work:w['expected']=expected
    if conf.get('staged_root'):
        configured=conf['staged_root']
        for w in work:
            root=Path(configured[w['source']] if isinstance(configured,dict) else configured)
            frozen_mount(root)
            w['staged_root']=str(root)
    bootstrap=[]
    for source,phase in [('reference_admin','bronze'),('geography','bronze'),('reference_admin','silver'),('geography','silver'),('geography','gold')]:
        bootstrap.append(command(['--sources',source,'--static-phase',phase,'--legacy-silver',
                                  '--build-id',token,'--required-scopes',json.dumps(sorted(expected))]))
    return dict(build_id=token,window=window,work=work,bootstrap=bootstrap[-1],bootstrap_commands=bootstrap,activate=activation_command(conf,token))

def acquire_provider(source,start,end,token,expected,mode='incremental',staged_root=None):
    sys.path.insert(0,'/opt/airflow/lakehouse-mounts/jobs/lakehouse')
    suffix='daily/'+token+'/'+start+'/'+source
    root=Path('/opt/airflow/provider-staging')/token/start/source
    if staged_root:
        requested=Path(staged_root);base,mount=frozen_mount(requested);mount=mount.resolve()
        local=(mount/requested.relative_to(base)).resolve()
        if mount not in local.parents:raise ValueError('Frozen staging escapes read-only mount')
        inventory=json.loads((local/'provider-manifests/inventory.json').read_text())
        unavailable=(inventory.get('source')==source and inventory.get('availability')=='no_finalized_runs')
        if inventory['scope_start']!=start or inventory['scope_end']!=end or not (any(r['source']==source for r in inventory['runs']) or unavailable):raise ValueError('Frozen inventory scope/source mismatch')
        # Spark independently verifies every manifest/raw checksum. This mode
        # replays frozen real inputs; it does not assert current cloud inventory.
        provider_root=str(requested)
    else:
        from acquire import stage
        stage(date.fromisoformat(start),date.fromisoformat(end),root/'provider-manifests',source,cache_root='/opt/airflow/lakehouse-mounts/supabase-sync')
        provider_root='/opt/spark/work-dir/supabase-sync/'+suffix
    return command(['--sources','providers','--provider-source',source,'--provider-root',provider_root,'--start',start,'--end',end,'--mode',mode,'--build-id',token,'--required-scopes',json.dumps(sorted(expected)),'--legacy-silver'])
