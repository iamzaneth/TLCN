"""Real Iceberg parity of raw providers and pinned legacy Silver revisions.

Only immutable archive I/O is replaced with a local temporary fixture here;
normalization, old summary transforms, evidence tables and Gold are real.
"""
from datetime import timedelta
import json
import hashlib
from pathlib import Path
import re
import tempfile

from pyspark.sql import SparkSession
import core
import sources
import provider
import legacy_provider
from legacy_local_fixture import batch as local_batch
from provider_equivalence_integration import fixture, DAY
from acceptance_support import select, compare, ORIGINAL_TABLE
from legacy_snapshots import PROVIDER_TABLES,capture


def tables(spark,label):
    mapping={name:'nessie.'+label+'.'+('s_' if name in core.SILVER else 'g_')+core.PHYSICAL.get(name,name)
             for name in core.SILVER+core.GOLD+('publication','current')}
    spark.sql('CREATE NAMESPACE nessie.'+label)
    ddl='\n'.join(line for line in (core.HERE/'schema.sql').read_text().splitlines() if not line.lstrip().startswith('--'))
    for statement in ddl.split(';'):
        if not statement.strip().startswith('CREATE TABLE'):continue
        original=re.search(r'CREATE TABLE IF NOT EXISTS ([\w.]+)',statement).group(1)
        name=next(name for name in mapping if ORIGINAL_TABLE(name)==original)
        statement=re.sub(r"LOCATION\s+'[^']+'",'',statement.replace(original,mapping[name],1))
        spark.sql(statement)
        spark.createDataFrame([],spark.table(mapping[name]).schema).writeTo(mapping[name]).append()
    return mapping


with tempfile.TemporaryDirectory(prefix='legacy-provider-e2e-') as tmp:
    root=Path(tmp)
    spark=(SparkSession.builder.master('local[1]').appName('legacy-provider-e2e')
        .config('spark.sql.catalog.nessie','org.apache.iceberg.spark.SparkCatalog')
        .config('spark.sql.catalog.nessie.type','hadoop')
        .config('spark.sql.catalog.nessie.warehouse',str(root/'warehouse'))
        .config('spark.sql.session.timeZone','UTC').config('spark.sql.shuffle.partitions','2').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    archived={}
    def archive(spark,path,dataset,batch,metadata=None):
        path=Path(path);sha=core.checksum(path);file_id=core.identity(dataset,sha,path.name)
        uri='s3a://lakehouse/bronze/'+dataset+'/'+sha+'/'+path.name
        record=dict(file_id=file_id,dataset_id=dataset,source_path=str(path),sha256=sha,bytes=path.stat().st_size,
                    bronze_uri=uri,batch_id=batch,metadata_json=core.encoded(metadata or {}))
        spark._lakehouse_input_files.append(record);archived[uri]=path
        return file_id
    sources.bronze=provider.bronze=archive
    legacy_provider.ensure_batch=local_batch
    legacy_provider.mirror=lambda spark,dataset,batch,files,**kwargs:(root.as_uri(),[
        (r['relative_file'],r['relative_file'].rsplit('.',1)[-1],r['bytes'],r['sha256'],archived[r['uri']].as_uri()) for r in files])
    try:
        policies=json.loads((core.HERE/'policies.json').read_text())
        for source in ('waqi','api_ninjas'):
            raw=root/source
            fixture(raw,[{'hour':0},{'hour':0,'aqi':70,'parent':0},
                         {'hour':1,'component':30.},{'hour':1,'component':40.},
                         {'hour':2,'failed':True},{'hour':3,'component':12.5}],source)
            left=tables(spark,source+'_raw');select(left)
            spark._lakehouse_input_files=[]
            expected=provider.ingest(spark,raw,'a'*64,DAY,DAY+timedelta(days=1),policies,source)
            core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()))
            import analytics,dimensional
            analytics.aggregate(spark,policies['period']);dimensional.materialize(spark)
            right=tables(spark,source+'_legacy');select(right)
            spark._lakehouse_input_files=[]
            contract={'build_id':'b'*64}
            scope='providers:'+str(DAY)+'/'+str(DAY+timedelta(days=1))+':'+source
            if source=='waqi':
                # A crash after writing normalized evidence must leave a failed
                # attempt that cannot feed Gold. Retry gets a new physical run.
                original_summary=legacy_provider.write_summaries
                def fail_summary(*args,**kwargs):raise RuntimeError('injected Silver summary failure')
                legacy_provider.write_summaries=fail_summary
                try:
                    try:legacy_provider.ingest_silver(spark,raw,'a'*64,DAY,DAY+timedelta(days=1),policies,source)
                    except RuntimeError as exc:assert 'injected Silver' in str(exc)
                    else:raise AssertionError('Silver failure injection did not fire')
                finally:legacy_provider.write_summaries=original_summary
                failed=spark.table('nessie.silver.ingestion_run').where("status='failed'").collect()
                assert len(failed)==1
                try:
                    legacy_provider.prepare_pinned(spark,capture(spark,PROVIDER_TABLES),failed[0].dataset_id,
                        failed[0].run_id,'a'*64,DAY,DAY+timedelta(days=1),source)
                except ValueError as exc:assert 'not successful' in str(exc)
                else:raise AssertionError('Failed Silver evidence accepted')
            actual=legacy_provider.ingest(spark,raw,'a'*64,DAY,DAY+timedelta(days=1),policies,source,contract,scope)
            core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()))
            analytics.aggregate(spark,policies['period']);dimensional.materialize(spark)
            assert actual==expected,(source,actual,expected)
            compare(spark,left,right,[n for n in core.SILVER+core.GOLD if n not in ('input_file','change_event')])
            pin=contract['legacy_provider_snapshots'][scope]
            replay=legacy_provider.prepare_pinned(spark,pin['manifest'],pin['dataset_id'],pin['run_id'],'a'*64,
                                                  DAY,DAY+timedelta(days=1),source)
            assert len(replay['all_obs'])==5
            assert len({r['revision_id'] for r in replay['all_obs']})==5
            if source=='api_ninjas':
                missing=root/'unavailable';(missing/'provider-manifests').mkdir(parents=True)
                inventory=dict(version=1,source=source,scope_start=str(DAY),scope_end=str(DAY+timedelta(days=1)),
                    runs=[],reporting_inventory=[],availability='no_finalized_runs',selection_verified=True,
                    checked_at_utc='2026-11-12T00:00:00Z',source_selection_sha256=hashlib.sha256(b'[]').hexdigest())
                (missing/'provider-manifests/inventory.json').write_text(core.encoded(inventory))
                before={name:core.snapshot(spark,core.table(name)) for name in core.SILVER+core.GOLD}
                unavailable=legacy_provider.ingest(spark,missing,'f'*64,DAY,DAY+timedelta(days=1),policies,source,
                                                  {'build_id':'e'*64},scope)
                assert unavailable['availability']['observations_fabricated'] is False
                assert before=={name:core.snapshot(spark,core.table(name)) for name in core.SILVER+core.GOLD}
            # Rewrite the current table head. The adapter must keep reading the
            # successful pinned run, and must not touch raw source files.
            spark.sql("DELETE FROM nessie.silver.provider_revision WHERE ingestion_run_id='"+pin['run_id']+"'")
            try:
                legacy_provider.prepare_pinned(spark,capture(spark,PROVIDER_TABLES),pin['dataset_id'],pin['run_id'],'a'*64,
                                                DAY,DAY+timedelta(days=1),source)
            except ValueError as exc:assert 'incomplete' in str(exc)
            else:raise AssertionError('Missing normalized revision evidence accepted')
            for path in (raw/'provider-manifests').rglob('*.json'):path.unlink()
            pinned=legacy_provider.prepare_pinned(spark,pin['manifest'],pin['dataset_id'],pin['run_id'],'a'*64,
                                                  DAY,DAY+timedelta(days=1),source)
            assert core.encoded(pinned)==core.encoded(replay)
            try:
                legacy_provider.prepare_pinned(spark,pin['manifest'],pin['dataset_id'],pin['run_id'],'f'*64,
                                                DAY,DAY+timedelta(days=1),source)
            except ValueError as exc:assert 'batch' in str(exc)
            else:raise AssertionError('Wrong batch accepted')
            print('LEGACY_PROVIDER_PARITY '+source,flush=True)
        print('LEGACY_PROVIDER_END_TO_END_PASSED',flush=True)
    finally:spark.stop()
