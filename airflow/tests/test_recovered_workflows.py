"""Retired planning assertions expressed against the two canonical DAG plans."""
from copy import deepcopy
from types import SimpleNamespace
from pathlib import Path
import ast,sys,types
from unittest.mock import patch
import pytest
# Exercise the actual pure command function without installing Airflow's Docker
# provider in the backend test environment. Real operator/DAG imports run in
# the clean-room scheduler as a separate integration gate.
source=Path(__file__).resolve().parents[1]/'dags/lakehouse_airflow.py'
node=next(n for n in ast.parse(source.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='spark_command')
scope={};exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),'exec'),scope)
module=types.ModuleType('lakehouse_airflow');module.spark_command=scope['spark_command']
with patch.dict(sys.modules,{'lakehouse_airflow':module}):
    from lakehouse_workflows import landing_plan,build_id,activation_command

TOKEN='a'*64

def args(command):
    return {name:command[index+1] for index,name in enumerate(command[:-1]) if name in ('--start','--end','--sources','--build-id','--required-scopes')}


def test_nonoverlapping_end_exclusive_bounded_chunks_and_leap_day():
    plan=landing_plan(dict(sources=['cams'],start_date='2003-01-03',end_date='2003-01-10',chunk_days=3),TOKEN)
    assert [(args(c)['--start'],args(c)['--end']) for c in plan['windows']]==[('2003-01-03','2003-01-06'),('2003-01-06','2003-01-09'),('2003-01-09','2003-01-10')]
    leap=landing_plan(dict(sources=['cams'],start_date='2024-02-29',end_date='2024-03-02',chunk_days=1),TOKEN)
    assert [(args(c)['--start'],args(c)['--end']) for c in leap['windows']]==[('2024-02-29','2024-03-01'),('2024-03-01','2024-03-02')]

@pytest.mark.parametrize('selection,expected',[
    ({'period_type':'month','year':2025,'month':2},('2025-02-01','2025-03-01')),
    ({'period_type':'month','year':2024,'month':2},('2024-02-01','2024-03-01')),
    ({'period_type':'month','year':2025,'month':12},('2025-12-01','2026-01-01')),
    ({'period_type':'year','year':2025},('2025-01-01','2026-01-01')),
])
def test_month_and_year_are_applied_to_all_cams_stages(selection,expected):
    plan=landing_plan(dict(sources=['cams'],**selection),TOKEN)
    for key in ('bronze_windows','silver_windows'):
        cmd=plan[key][0]
        assert (args(cmd)['--start'],args(cmd)['--end'])==expected
    gold=plan['windows']
    assert args(gold[0])['--start']==expected[0] and args(gold[-1])['--end']==expected[1]
    assert all(args(a)['--end']==args(b)['--start'] for a,b in zip(gold,gold[1:]))

@pytest.mark.parametrize('selection',[
    {'period_type':'month','year':2025}, {'period_type':'month','year':2025,'month':13},
    {'period_type':'year','year':True}, {'period_type':'year','year':2025,'month':1},
    {'period_type':'month','year':2025,'month':2,'start_date':'2025-02-01','end_date':'2025-03-01'},
    {'period_type':'date_range','year':2025}, {'period_type':'quarter'},
])
def test_invalid_period_selection_fails_closed(selection):
    with pytest.raises(ValueError):landing_plan(dict(sources=['cams'],**selection),TOKEN)

def test_trigger_form_null_dates_preserve_legacy_defaults_and_explicit_dates():
    conf={'period_type':'date_range','year':None,'month':None,'start_date':None,'end_date':None}
    plan=landing_plan(conf,TOKEN)
    assert args(plan['silver_windows'][0])['--start']=='2003-01-01'
    conf.update(start_date='2025-04-01',end_date='2025-05-01')
    assert args(landing_plan(conf,TOKEN)['silver_windows'][0])['--end']=='2025-05-01'
    conf.update(period_type='month',year=2025,month=1,start_date='',end_date='')
    assert (args(landing_plan(conf,TOKEN)['silver_windows'][0])['--start'],args(landing_plan(conf,TOKEN)['silver_windows'][0])['--end'])==('2025-01-01','2025-02-01')
    conf.update(period_type='date_range',start_date='0001-01-01',end_date='0007-01-01')
    with pytest.raises(ValueError,match='date_range requires empty year and month'):
        landing_plan(conf,TOKEN)


@pytest.mark.parametrize('conf',[{'start_date':'2003-01-03'},{'end_date':'2003-01-04'},
    {'schema':'silver'},{'schema':'gold;drop'},{'overwrite':True},{'delete_old':True},
    {'force':True},{'contract':'anything'},{'gold':{'reset_cams':True}},
    {'chunk_days':0},{'chunk_days':32},{'chunk_days':True},
    {'start_date':'2003-01-03','end_date':'2003-01-03'}])
def test_unsafe_unknown_partial_or_invalid_scopes_fail_closed(conf):
    with pytest.raises(ValueError):landing_plan(dict(sources=['cams'],**conf),TOKEN)


def test_default_plan_contains_all_sources_and_bounded_complete_inventory():
    plan=landing_plan({},TOKEN)
    assert args(plan['static'])['--sources']=='geography,waqi,emissions'
    assert args(plan['windows'][0])['--start']=='2003-01-01'
    assert args(plan['windows'][-1])['--end']=='2026-01-02'
    assert len(plan['windows'])==601
    for command in [plan['static']]+plan['windows']:
        assert args(command)['--build-id']==TOKEN and '--required-scopes' in command
    assert '--activate-build' in plan['activate']
    with pytest.raises(ValueError):landing_plan(dict(sources=['cams'],start_date='2003-01-01',end_date='2026-01-02',chunk_days=1),TOKEN)


def test_daily_uses_ordered_legacy_reference_phases_and_provider_contract():
    import json
    from datetime import datetime,timezone
    with patch.dict(sys.modules,{'lakehouse_airflow':module}):
        from lakehouse_workflows import resolve_daily
    plan=resolve_daily(dag_run=SimpleNamespace(conf={'business_date':'2026-11-05','reconcile_days':1},
        dag_id='supabase_daily_to_gold',run_id='test'),data_interval_end=datetime(2026,11,5,17,tzinfo=timezone.utc))
    commands=plan['bootstrap_commands']
    assert [(c[c.index('--sources')+1],c[c.index('--static-phase')+1]) for c in commands]==[
        ('reference_admin','bronze'),('geography','bronze'),('reference_admin','silver'),('geography','silver'),('geography','gold')]
    assert all('--legacy-silver' in command for command in commands)
    expected=set(json.loads(commands[0][commands[0].index('--required-scopes')+1]))
    assert {'reference_admin-silver:full_snapshot','geography-silver:full_snapshot'}<=expected
    assert len(plan['work'])==2
    assert all(set(item['expected'])==expected for item in plan['work'])


def test_preview_scope_does_not_mutate_defaults_and_identity_is_retry_stable():
    conf=dict(sources=['geography','cams'],start_date='2003-01-03',end_date='2003-01-04',chunk_days=1,publish_gold=False)
    old=deepcopy(conf);plan=landing_plan(conf,TOKEN)
    assert len(plan['windows'])==1 and '--validate-only' in plan['activate'] and conf==old
    assert args(landing_plan({},TOKEN)['windows'][0])['--start']=='2003-01-01'
    context={'dag_run':SimpleNamespace(dag_id='landing_batch_to_gold',run_id='first')}
    assert build_id(context)==build_id(context)
    assert build_id(context)!=build_id({'dag_run':SimpleNamespace(dag_id='landing_batch_to_gold',run_id='second')})


def test_prepublication_failure_is_explicit_typed_and_cannot_skip_validation():
    command=activation_command({'fail_before_publication':True},TOKEN)
    assert '--activate-build' in command and '--fail-before-pointer' in command
    assert '--validate-only' not in command
    with pytest.raises(ValueError):activation_command({'fail_before_publication':'yes'},TOKEN)


def test_frozen_provider_replay_reads_landing_and_rejects_mount_escape(tmp_path,monkeypatch):
    import json
    with patch.dict(sys.modules,{'lakehouse_airflow':module}):
        import lakehouse_workflows as workflow
    base=Path('/opt/spark/work-dir/landing');mount=tmp_path/'landing';local=mount/'providers/frozen/provider-manifests'
    local.mkdir(parents=True)
    (local/'inventory.json').write_text(json.dumps(dict(scope_start='2026-11-05',scope_end='2026-11-06',runs=[dict(source='api_ninjas')])))
    monkeypatch.setattr(workflow,'FROZEN_MOUNTS',{base:mount})
    root=str(base/'providers/frozen')
    result=workflow.acquire_provider('api_ninjas','2026-11-05','2026-11-06',TOKEN,['scope'],staged_root=root)
    assert result[result.index('--provider-root')+1]==root
    for unsafe in ['/tmp/frozen',str(base),str(base/'providers/../../../outside')]:
        with pytest.raises(ValueError):workflow.frozen_mount(unsafe)
    (mount/'escape').symlink_to(tmp_path,target_is_directory=True)
    with pytest.raises(ValueError,match='escapes read-only mount'):
        workflow.acquire_provider('api_ninjas','2026-11-05','2026-11-06',TOKEN,['scope'],staged_root=str(base/'escape/frozen'))


def test_cams_uses_one_full_bronze_and_silver_then_bounded_gold():
    import json
    plan=landing_plan(dict(sources=['cams'],start_date='2003-01-03',end_date='2003-01-08',chunk_days=2),TOKEN)
    bronze=plan['bronze_windows'];silver=plan['silver_windows'];gold=plan['windows']
    assert len(bronze)==len(silver)==1 and len(gold)==3
    for phase,commands in [('bronze',bronze),('silver',silver)]:
        assert (args(commands[0])['--start'],args(commands[0])['--end'])==('2003-01-03','2003-01-08')
        assert commands[0][commands[0].index('--cams-phase')+1]==phase
    expected=json.loads(args(plan['static'])['--required-scopes'])
    assert len([s for s in expected if s.startswith('cams-bronze:')])==1
    assert len([s for s in expected if s.startswith('cams-silver:')])==1
    assert len([s for s in expected if s.startswith('cams:')])==3
    assert all(json.loads(args(c)['--required-scopes'])==expected for c in bronze+silver+gold)


def test_all_sources_have_bronze_and_silver_scopes_before_gold():
    import json
    plan=landing_plan({},TOKEN)
    assert len(plan['all_bronze'])==4 and len(plan['all_silver'])==4
    expected=set(json.loads(args(plan['static'])['--required-scopes']))
    for source in ('geography','waqi','emissions'):
        assert {source+'-bronze:full_snapshot',source+'-silver:full_snapshot',source+':full_snapshot'}<=expected
    for command in plan['all_bronze']+plan['all_silver']+plan['windows']:
        assert set(json.loads(args(command)['--required-scopes']))==expected
    assert plan['static'][plan['static'].index('--static-phase')+1]=='gold'


def test_legacy_silver_plan_applies_same_contract_to_every_build_phase():
    plan = landing_plan(dict(legacy_silver=True, start_date='2025-01-01', end_date='2025-01-02'), TOKEN)
    for command in [plan['static']] + plan['all_bronze'] + plan['all_silver'] + plan['windows']:
        assert '--legacy-silver' in command
    assert '--legacy-silver' not in plan['activate']
    with pytest.raises(ValueError, match='legacy_silver'):
        landing_plan(dict(legacy_silver='yes'), TOKEN)


def test_legacy_five_sources_and_old_gold_configuration():
    gold = dict(dataset_id='5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f',
                start_date='2025-01-01', end_date='2025-01-02', chunk_days=14, allow_validation=False)
    plan = landing_plan(dict(legacy_silver=True, gold=gold, publish_gold=False), TOKEN)
    assert set(plan['bronze_by_source']) == {'reference_admin','geography','waqi','emissions','cams'}
    assert set(plan['silver_by_source']) == set(plan['bronze_by_source'])
    assert plan['publish_gold'] is False
    gold['dataset_id'] = '0'*64
    with pytest.raises(ValueError, match='identity'):
        landing_plan(dict(legacy_silver=True, gold=gold), TOKEN)


def test_writer_inventory_blocks_active_tasks_and_allows_infrastructure(monkeypatch):
    import io
    import json
    import urllib.request
    running_spark_writers=landing_plan.__globals__['running_spark_writers']
    inventory=[{'Id':'a'*64,'Image':'air-quality-spark:3.5.4-iceberg-1.7.1','Labels':{'com.docker.compose.service':'spark-master'}},
               {'Id':'b'*64,'Image':'air-quality-spark:3.5.4-iceberg-1.7.1','Labels':{'com.docker.compose.service':'spark-worker'}}]
    top={'Titles':['PID','CMD'],'Processes':[['1','org.apache.spark.deploy.master.Master']]}
    monkeypatch.setattr(urllib.request,'urlopen',lambda url,**kw:io.BytesIO(json.dumps(top if url.endswith('/top') else inventory).encode()))
    assert running_spark_writers() is False
    inventory.append({'Image':'other','Labels':{'aq.lakehouse.writer':'true'}})
    assert running_spark_writers() is True
    inventory[-1]={'Image':'air-quality-spark:3.5.4-iceberg-1.7.1','Labels':{}}
    assert running_spark_writers() is True
    inventory.pop()
    top['Processes'].append(['2','java org.apache.spark.deploy.SparkSubmit manual.py'])
    assert running_spark_writers() is True
    monkeypatch.setattr(urllib.request,'urlopen',lambda *a,**kw:(_ for _ in ()).throw(OSError('unavailable')))
    with pytest.raises(OSError):running_spark_writers()


def test_busy_kernel_fence_preserves_previous_terminal_build_lease(monkeypatch):
    import json
    from contextlib import contextmanager
    from unittest.mock import MagicMock
    namespace=landing_plan.__globals__
    previous={'dag_id':'old','run_id':'old-run'}
    lock=SimpleNamespace(get_val=lambda:json.dumps(previous))
    session=MagicMock()
    pool_query=MagicMock();pool_query.filter.return_value.with_for_update.return_value.one.return_value=object()
    lock_query=MagicMock();lock_query.filter.return_value.one_or_none.return_value=lock
    run_query=MagicMock();run_query.filter.return_value.one_or_none.return_value=SimpleNamespace(state='failed')
    task_query=MagicMock();task_query.filter.return_value.count.return_value=0
    session.query.side_effect=[pool_query,lock_query,run_query,task_query]
    models=types.ModuleType('airflow.models')
    for name in ('Variable','Pool','DagRun','TaskInstance'):setattr(models,name,MagicMock())
    sessions=types.ModuleType('airflow.utils.session')
    @contextmanager
    def create_session():yield session
    sessions.create_session=create_session
    monkeypatch.setitem(namespace,'running_spark_writers',lambda:False)
    monkeypatch.setitem(namespace,'update_writer_fence',lambda *args:False)
    with patch.dict(sys.modules,{'airflow.models':models,'airflow.utils.session':sessions}):
        assert namespace['acquire_build_lease'](dag_run=SimpleNamespace(dag_id='new',run_id='new-run')) is False
    session.delete.assert_not_called()
    models.Variable.set.assert_not_called()
