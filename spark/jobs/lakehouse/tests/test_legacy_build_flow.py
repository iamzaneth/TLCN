"""Exercise coordinated legacy build transitions without external services."""
import json
import sys
import types
import pytest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock


def test_all_legacy_scopes_flow_to_activation(tmp_path, monkeypatch):
    import core, run, legacy_workflow, legacy_snapshots, dependencies, analytics, dimensional, static_staging, cams
    from airflow.tests.test_recovered_workflows import landing_plan

    datasets = run.DATASET
    for kind in ('reference_admin','geography','waqi','emissions','cams'):
        base=tmp_path/datasets[kind]; base.mkdir(parents=True,exist_ok=True)
        (base/'source.csv').write_text(kind)
    metadata=tmp_path/datasets['geography']/'json'/'vn_provinces_metadata.json'
    metadata.parent.mkdir();metadata.write_text('{}')
    monkeypatch.setattr(run,'source_paths',lambda root,kind,*args: [root/datasets[kind]/'source.csv'])
    fake=MagicMock(); fake.stop=lambda:None
    ledger={'candidate':None,'activated':False}
    class Row:
        def __init__(self,value):self.__dict__.update(value)
    class Query:
        def __init__(self,name):self.name=name;self.condition=''
        def where(self,condition):self.condition=str(condition);return self
        def select(self,*args):return self
        def limit(self,*args):return self
        def collect(self):
            if self.name==core.table('publication') and not self.condition.startswith('operation=') and ledger['candidate']:
                return [Row(ledger['candidate'])]
            return []
    fake.table.side_effect=lambda name:Query(name)
    monkeypatch.setattr(run,'spark_session',lambda:fake)
    monkeypatch.setattr(run,'bootstrap',lambda spark:None)
    monkeypatch.setattr(run,'recover',lambda spark,candidate=None:candidate)
    monkeypatch.setattr(core,'staged',lambda spark,build:ledger['candidate'])
    monkeypatch.setattr(core,'definition_files',lambda:[])
    monkeypatch.setattr(core,'archive_definition',lambda *args:[])
    monkeypatch.setattr(core,'archive_input_inventory',lambda *args:{'inventory_file_id':'i','inventory_sha256':'s'})
    monkeypatch.setattr(core,'upsert',lambda *args:None)
    monkeypatch.setattr(run,'validate',lambda spark:{})
    monkeypatch.setattr(dependencies,'policy_plan',lambda *args:{'required':{}})
    monkeypatch.setattr(dependencies,'scientific_definition_guard',lambda *args:{})
    monkeypatch.setattr(dimensional,'validate_relationships',lambda spark:None)
    monkeypatch.setattr(dimensional,'materialize',lambda *args,**kwargs:{})
    monkeypatch.setattr(analytics,'native',lambda spark:{})
    monkeypatch.setattr(analytics,'aggregate',lambda *args,**kwargs:{})
    monkeypatch.setattr(analytics,'metric_aggregates',lambda *args,**kwargs:{})
    monkeypatch.setattr(legacy_snapshots,'verify_build_snapshots',lambda *args:None)
    def publication(spark,inputs,policies,counts,operation='build',**kwargs):
        record=dict(publication_id='p',inputs_json=json.dumps(inputs),policies_json=json.dumps(policies),snapshots_json='{}')
        if operation.startswith('stage:'):ledger['candidate']=record
        if operation.startswith('activate:'):ledger['activated']=True
        return record
    monkeypatch.setattr(run,'publication',publication)
    def archive(spark,root,dataset,paths,batch):
        return [dict(relative_path=str(p.relative_to(root)),record=dict(dataset_id=dataset,sha256=core.checksum(p),bytes=p.stat().st_size,bronze_uri='s3a://lakehouse/bronze/test',file_id='f')) for p in paths]
    monkeypatch.setattr(static_staging,'archive_sources',archive)
    @contextmanager
    def restored(spark,records,hashes):yield tmp_path
    monkeypatch.setattr(static_staging,'restored_sources',restored)
    def manifest(tables):
        pins={name:1 for name in tables}
        return dict(version=1,snapshots=pins,fingerprint=core.identity('legacy-silver-snapshots-v1',pins))
    def static(spark,kind,contract,batch,records,metadata):
        if kind!='reference_admin':legacy_snapshots.bind_build(contract,manifest(legacy_workflow.INVENTORIES[kind]),kind)
        return dict(legacy_dataset_id='ds')
    def cams_silver(spark,contract,batch,slices,start,end):
        legacy_snapshots.bind_build(contract,manifest(legacy_snapshots.CAMS_TABLES),'cams')
        return dict(legacy_dataset_id='cams')
    monkeypatch.setattr(legacy_workflow,'static_silver',static)
    monkeypatch.setattr(legacy_workflow,'cams_silver',cams_silver)
    monkeypatch.setattr(legacy_workflow,'cams_gold',lambda *args:{})
    monkeypatch.setattr(cams,'stage_bronze',lambda *args:{'slices':[{'name':'field'}]})
    sql=types.ModuleType('pyspark.sql');sql.functions=MagicMock()
    monkeypatch.setitem(sys.modules,'pyspark',types.ModuleType('pyspark'))
    monkeypatch.setitem(sys.modules,'pyspark.sql',sql)
    token='a'*64
    plan=landing_plan(dict(legacy_silver=True,start_date='2025-01-01',end_date='2025-01-02'),token)
    commands=plan['all_bronze']+plan['all_silver']+[plan['static']]+plan['windows']+[plan['activate']]
    for command in plan['all_bronze'][:2]:
        argv=command[command.index('/opt/spark/work-dir/jobs/lakehouse/run.py')+1:]
        monkeypatch.setattr(sys,'argv',['run.py','--landing',str(tmp_path)]+argv)
        run.main()
    premature=plan['silver_by_source']['geography']
    argv=premature[premature.index('/opt/spark/work-dir/jobs/lakehouse/run.py')+1:]
    monkeypatch.setattr(sys,'argv',['run.py','--landing',str(tmp_path)]+argv)
    with pytest.raises(ValueError,match='reference Silver must complete'):
        run.main()
    for command in commands:
        if command is plan['windows'][0]:
            # Gold must use its pinned Silver inventory, not rehash or read the
            # original archive for every 14-day chunk.
            (tmp_path/datasets['cams']/'source.csv').unlink()
        argv=command[command.index('/opt/spark/work-dir/jobs/lakehouse/run.py')+1:]
        monkeypatch.setattr(sys,'argv',['run.py','--landing',str(tmp_path)]+argv)
        run.main()
    assert ledger['activated']
    contract=json.loads(ledger['candidate']['inputs_json'])['__build_contract__']
    assert set(contract['completed_scopes'])==set(contract['expected_scopes'])
