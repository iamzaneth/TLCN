"""Provider build pins must survive shared-table head changes without fallback."""
import pytest
import core
import legacy_provider
from types import SimpleNamespace
from unittest.mock import Mock
from legacy_snapshots import PROVIDER_TABLES


def test_retry_reuses_original_provider_scope_pins(monkeypatch):
    original=dict(dataset_id='dataset',run_id='run',batch_id='batch',manifest={'original':True})
    contract={'legacy_provider_snapshots':{'scope':original}}
    monkeypatch.setattr(legacy_provider,'ingest_silver',lambda *args:dict(original,manifest={'new_head':True}))
    seen=[]
    def prepare(spark,manifest,*args):
        seen.append(manifest)
        return {'availability':{'status':'no_finalized_runs'}}
    monkeypatch.setattr(legacy_provider,'prepare_pinned',prepare)
    result=legacy_provider.ingest(None,None,'batch',None,None,{},'waqi',contract,'scope')
    assert 'availability' in result and seen==[original['manifest']]
    assert contract['legacy_provider_snapshots']['scope']==original
    monkeypatch.setattr(legacy_provider,'ingest_silver',lambda *args:dict(original,run_id='other'))
    with pytest.raises(ValueError,match='changed during build'):
        legacy_provider.ingest(None,None,'batch',None,None,{},'waqi',contract,'scope')


def test_legacy_activation_requires_exact_provider_scope_pins():
    scope='providers:2024-02-29/2024-03-01:waqi'
    contract=dict(build_id='build',silver_contract='legacy-v1',expected_scopes=[scope],completed_scopes=[scope])
    with pytest.raises(ValueError,match='scope inventory'):core.validate_build_contract(contract,'build')
    snapshots={name:1 for name in PROVIDER_TABLES}
    manifest=dict(version=1,snapshots=snapshots,fingerprint=core.identity('legacy-silver-snapshots-v1',snapshots))
    contract['legacy_provider_snapshots']={scope:dict(dataset_id='dataset',run_id='run',batch_id='batch',manifest=manifest)}
    assert core.validate_build_contract(contract,'build')
    contract['legacy_provider_snapshots'][scope]['manifest']['snapshots'][next(iter(PROVIDER_TABLES))]=2
    with pytest.raises(ValueError,match='fingerprint'):core.validate_build_contract(contract,'build')


def test_ninjas_migration_validates_every_type_before_altering_any_table():
    def field(kind):return SimpleNamespace(nullable=False,dataType=SimpleNamespace(simpleString=lambda:kind))
    good=dict(admin_unit_version_id=field('string'),admin_code=field('string'),overall_aqi=field('int'))
    def table(name):
        schema=dict(good)
        if name.endswith('hourly_measurement'):schema['admin_unit_version_id']=field('bigint')
        return SimpleNamespace(schema=schema)
    sql=Mock();spark=SimpleNamespace(table=table,sql=sql)
    with pytest.raises(ValueError,match='Unsupported legacy provider schema'):
        legacy_provider.migrate_summary_nullability(spark)
    sql.assert_not_called()


def test_provider_pins_survive_new_geography_build_before_unchanged_provider_skip():
    scope='providers:2024-02-29/2024-03-01:waqi'
    snapshots={name:1 for name in PROVIDER_TABLES}
    manifest=dict(version=1,snapshots=snapshots,fingerprint=core.identity('legacy-silver-snapshots-v1',snapshots))
    pin=dict(dataset_id='dataset',run_id='run',batch_id='batch',manifest=manifest)
    inputs={scope:{'batch_id':'batch'},'__build_contract__':{'legacy_provider_snapshots':{scope:pin}}}
    legacy_provider.archive_scope_pins(inputs)
    # Several geography phases replace/archive the build contract before an
    # unchanged provider is processed. Its source entry must retain the pin.
    inputs['__build_contract__']={'build_id':'new'}
    legacy_provider.reuse_scope_pin(inputs['__build_contract__'],scope,inputs[scope])
    assert inputs['__build_contract__']['legacy_provider_snapshots'][scope]==pin
    assert core.validate_build_contract(dict(inputs['__build_contract__'],silver_contract='legacy-v1',
        expected_scopes=[scope],completed_scopes=[scope]),'new')
    inputs[scope]['batch_id']='other'
    with pytest.raises(ValueError,match='verified Silver snapshot'):
        legacy_provider.reuse_scope_pin({'build_id':'other'},scope,inputs[scope])
