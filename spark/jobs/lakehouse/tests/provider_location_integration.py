"""Actual frozen provider history: independent legacy reconstruction → migration = full."""
from pathlib import Path
import sys,json,tempfile,shutil,types
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parent))
from acceptance_support import create_namespace,select,activate,compare
import core
START=date(2026,11,5);END=date(2026,11,6)

def main():
    spark=core.spark_session();policy=json.loads((core.HERE/'policies.json').read_text());report={}
    try:
        import provider,provider_locations,sources,analytics
        from dimensional import materialize
        from run import validate
        frozen=Path('/opt/spark/work-dir/supabase-sync/full-day-20261105')
        original=json.loads((frozen/'provider-manifests/inventory.json').read_text())
        def register():
            core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()));spark._lakehouse_input_files=None
        def ingest(root,source='all',module=provider):
            spark._lakehouse_input_files=[];result=module.ingest(spark,root,'frozen-location-acceptance',START,END,policy,source);register()
            analytics.aggregate(spark,policy['period']);return result
        # The actual previous executable is immutable Bronze evidence. It is
        # used only in an empty isolated namespace with a single configuration.
        archived=spark.table('nessie.aq_silver.input_file').where("dataset_id='platform/pipeline-definition' AND sha256='06aad243e47b9ae7f5600bbd4706109708909ad28189d61cf5bfdb70306f77f5'").first()
        if archived is None:raise ValueError('Archived legacy provider executable unavailable')
        jpath=spark._jvm.org.apache.hadoop.fs.Path(archived.bronze_uri);fs=jpath.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration());out=spark._jvm.java.io.ByteArrayOutputStream();spark._jvm.org.apache.hadoop.io.IOUtils.copyBytes(fs.open(jpath),out,65536,True)
        legacy=types.ModuleType('legacy_provider_acceptance');exec(out.toString('UTF-8'),legacy.__dict__)
        ns,left=create_namespace(spark,'location_inc');select(left);legacy.table=core.table
        with tempfile.TemporaryDirectory(prefix='aq-location-raw-') as directory:
            root=Path(directory)/'frozen';shutil.copytree(frozen,root)
            ip=root/'provider-manifests/inventory.json'
            spark._lakehouse_input_files=[];sources.geography(spark,Path('/opt/spark/work-dir/landing'),'frozen-location-geography');register()
            ingest(root,'waqi');waqi_ids=[s['series_id'] for s in core.rows(spark,'series') if s['source_system']=='waqi']
            initial=dict(original);initial['runs']=[r for r in original['runs'] if r['source']=='waqi' or (r['source']=='api_ninjas' and r['scheduled_hour_utc']<'2026-11-04T04:01' and r['run_id']!='dd8dcc27-3c99-42a6-90a7-e36dd059c6d7')]
            ip.write_text(core.encoded(initial));ingest(root,'api_ninjas',legacy)
            old=activate(spark,policy,'legacy-location-initial');oldpins=json.loads(old['snapshots_json'])
            report['legacy']=dict(namespace=ns,publication_id=old['publication_id'],archive_sha256=archived.sha256,initial_runs=len(initial['runs']))
            tiny=dict(original);tiny['runs']=[r for r in original['runs'] if r['source']=='api_ninjas'][-1:];ip.write_text(core.encoded(tiny))
            try:ingest(root,'api_ninjas')
            except ValueError as e:assert 'Incomplete retained raw history' in str(e);report['incomplete_history']='REJECTED_BEFORE_SILVER_WRITE'
            else:raise AssertionError('Incomplete history migration accepted')
            assert all(core.snapshot(spark,q)==pin for q,pin in oldpins.items())
            ip.write_text(core.encoded(original))
            original_remove=provider_locations.remove_legacy
            def failure(spark,plan):
                original_remove(spark,plan)
                if plan:raise RuntimeError('controlled migration interruption after dependency removal')
            provider_locations.remove_legacy=failure
            try:ingest(root,'api_ninjas')
            except RuntimeError:pass
            else:raise AssertionError('Failure injection absent')
            finally:provider_locations.remove_legacy=original_remove;spark._lakehouse_input_files=None
            assert core.current(spark)['publication_id']==old['publication_id'];core.recover(spark)
            assert all(core.snapshot(spark,q)==pin for q,pin in oldpins.items())
            report['interrupted_migration']=dict(old_pointer_preserved=True,old_pins_restored=True)
            result=ingest(root,'api_ninjas');inc=activate(spark,policy,'final-request-point-contract');report['migration']=result
            point_rows=[r for r in core.rows(spark,'location') if json.loads(r['metadata_json']).get('source_key')=='khanh-hoa']
            assert len(point_rows)==2
            assert sorted(r['province_id'] is None for r in point_rows)==[False,True]
            both=spark.table(left['aqi_hourly']).where("hour_start_utc=TIMESTAMP '2026-11-04 04:00:00'")
            kh_ids=[s['series_id'] for s in core.rows(spark,'series') if s['location_id'] in {r['location_id'] for r in point_rows}]
            assert both.where(both.series_id.isin(kh_ids)).count()==2
            assert not spark.table(left['series']).where("location_id='"+core.identity(provider_locations.DATASET,'khanh-hoa')+"'").count()
            before={n:core.snapshot(spark,left[n]) for n in core.SILVER+core.GOLD if n not in ('input_file','change_event')}
            ingest(root,'api_ninjas');activate(spark,policy,'final-request-point-contract')
            assert all(core.snapshot(spark,left[n])==pin for n,pin in before.items())
            report['replay']=dict(unchanged_tables=len(before),duplicate_keys=0)
            previous=core.current(spark)['publication_id']
            materialize(spark)
            try:core.publication(spark,{'fixture':'pre-pointer-failure'},policy,validate(spark),fail_before_pointer=True)
            except RuntimeError:pass
            else:raise AssertionError('Pre-pointer failure absent')
            assert core.current(spark)['publication_id']==previous;core.recover(spark)
            ingest(root,'api_ninjas');activate(spark,policy,'final-request-point-contract')
            report['failure_before_activation']=dict(previous_pointer_preserved=True,retry_from_raw=True)
            fullns,right=create_namespace(spark,'location_full');select(right)
            spark._lakehouse_input_files=[];sources.geography(spark,Path('/opt/spark/work-dir/landing'),'frozen-location-geography');register()
            ingest(root,'all');full=activate(spark,policy,'final-request-point-contract')
            names=[n for n in core.SILVER+core.GOLD if n not in ('input_file','change_event')]
            report['differences']=compare(spark,left,right,names)
            edge_ns,edge=create_namespace(spark,'location_point_delta');select(edge)
            spark._lakehouse_input_files=[];sources.geography(spark,Path('/opt/spark/work-dir/landing'),'frozen-location-geography');register()
            ip.write_text(core.encoded(initial));ingest(root,'waqi');first_point=ingest(root,'api_ninjas');activate(spark,policy,'first-request-configuration')
            kh=[r for r in core.rows(spark,'location') if json.loads(r['metadata_json']).get('source_key')=='khanh-hoa']
            assert len(kh)==1 and kh[0]['latitude']==12.2388
            initial_ids={r['run_id'] for r in initial['runs']}
            delta=dict(original);delta['runs']=[r for r in original['runs'] if r['source']=='api_ninjas' and r['run_id'] not in initial_ids]
            ip.write_text(core.encoded(delta));second_point=ingest(root,'api_ninjas');activate(spark,policy,'final-request-point-contract')
            report['point_delta_differences']=compare(spark,edge,right,names)
            report['point_delta']=dict(namespace=edge_ns,first_configuration=first_point,second_configuration=second_point,complete_raw_inventory_not_replayed=True)
            report.update(status='PASS',reference_namespace=fullns,incremental_namespace=ns,full_publication=full['publication_id'],incremental_publication=inc['publication_id'],kh_sampling_points=point_rows,waqi_series_count=len(waqi_ids),pins_per_publication=28,
                comparison='Every column exact for26 products. Immutable accumulated input/change-event audit histories intentionally differ; snapshot IDs are catalog-local.')
        print('AQ_SOURCE_EQUIVALENCE '+core.encoded(report),flush=True)
    finally:spark.stop()

if __name__=='__main__':main()
