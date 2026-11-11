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
