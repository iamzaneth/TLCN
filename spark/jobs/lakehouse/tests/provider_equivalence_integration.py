"""Frozen finalized raw-provider manifests through Bronze, Silver and Gold."""
from pathlib import Path
import sys,json,tempfile,time,hashlib,argparse
from datetime import datetime,date,timedelta,timezone
sys.path.insert(0,str(Path(__file__).resolve().parent))
from acceptance_support import create_namespace,select,activate,compare
import core

DAY=date(2024,2,29);AT=datetime(2024,2,28,17,tzinfo=timezone.utc)


def fixture(root,revisions,source="waqi"):
    base=root/'provider-manifests';base.mkdir(parents=True,exist_ok=True)
    runs=[];key='123' if source=='waqi' else 'hanoi'
    for index,options in enumerate(revisions):
        run_id='00000000-0000-4000-8000-'+str(index+1).zfill(12)
        hour=AT+timedelta(hours=options.get('hour',0));observed=AT+timedelta(hours=options.get('observed_hour',options.get('hour',0)),minutes=options.get('minute',0))
        prefix=source+'/'+hour.strftime('%Y/%m/%d/%H')+'/'+run_id
        raw=dict(status='ok',data=dict(idx=123,time={'iso':observed.isoformat()},aqi=options.get('aqi',50),city={'name':'Fixture station'},iaqi={'pm25':{'v':options.get('component',20.)}}))
        if options.get('no_component'):raw['data']['iaqi']={}
        if source=='api_ninjas':
            raw={'overall_aqi':options.get('aqi',50),'PM2.5':{'aqi':options.get('component',20.),'concentration':options.get('native_value',6.5),'unit':'native_unknown'}}
            if options.get('no_component'):raw.pop('PM2.5')
        raw_path=prefix+'/'+key+'.raw.json';path=base/raw_path;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(core.encoded(raw))
        record=dict(**{('requested_source_uid' if source=='waqi' else 'location_key'):key},outcome='valid',raw_stored=True,raw_object_path=raw_path,payload_sha256=core.checksum(path),
            collected_at_utc=(hour+timedelta(minutes=index+1)).isoformat(),validation_status='valid')
        if source=='api_ninjas':record.update(latitude=options.get('latitude',21.0285),longitude=options.get('longitude',105.8542),province_name='Hà Nội')
        if options.get('unknown_parent'):record['supersedes_revision_id']='f'*64
        if options.get('parent') is not None:record['supersedes_revision_id']=runs[options['parent']]['revision_id']
        if options.get('failed'):
            path.write_bytes(b'HTTP 500 upstream unavailable')
            record.update(outcome='failed',validation_status='invalid',payload_sha256=core.checksum(path))
        if options.get('operation'):record['operation']=options['operation']
        if options.get('component_error'):record.update(outcome='partial',validation_status='partial',validation_errors={'pm25':'provider_invalid'})
        manifest=dict(source=source,collection_run_id=run_id,scheduled_hour_utc=hour.isoformat(),attempt_number=1,status='succeeded',expected_records=1,successful_records=1,failed_records=0,records=[record])
        if options.get('failed'):manifest.update(status='partial',successful_records=0,failed_records=1)
        manifest_path=base/prefix/'manifest.json';manifest_path.write_text(core.encoded(manifest))
        runs.append(dict(source=source,run_id=run_id,scheduled_hour_utc=hour.isoformat(),attempt_number=1,status='succeeded',expected_records=1,successful_records=1,failed_records=0,
            manifest_relative_path=prefix+'/manifest.json',manifest_sha256=core.checksum(manifest_path),revision_id=core.identity(run_id,key,record['payload_sha256'])))
        if options.get('failed'):runs[-1].update(status='partial',successful_records=0,failed_records=1)
    inventory=dict(version=1,scope_start=str(DAY),scope_end=str(DAY+timedelta(days=1)),runs=[{k:v for k,v in r.items() if k!='revision_id'} for r in runs],
        reporting_inventory=[dict(source=source,source_key=key,name='Fixture station',active_from=str(DAY),active_until=str(DAY+timedelta(days=1)))])
    (base/'inventory.json').write_text(core.encoded(inventory))
    return runs


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source',choices=['waqi','api_ninjas'],default='waqi');args=parser.parse_args();source=args.source
    spark=core.spark_session();policies=json.loads((core.HERE/'policies.json').read_text());report=dict(cases={},source=source,gate='INCOMPLETE')
    try:
        import provider,analytics
        ns,left=create_namespace(spark,'provider_inc');select(left)
        with tempfile.TemporaryDirectory(prefix='aq-provider-matrix-') as directory:
            root=Path(directory)
            revisions=[{'hour':0},{'hour':1},{'hour':0,'component':30.,'parent':0},{'hour':0,'component':30.,'aqi':70,'parent':2},
                {'hour':0,'component':31.,'aqi':70,'parent':3,'no_component':True},
                {'hour':1,'component':80.}, # ambiguous component-only correction
                {'hour':1,'component':90.}, # quarantined evidence crosses chunks
                {'hour':2,'minute':15},{'hour':2,'minute':40,'component':12.5},{'hour':2,'failed':True}]
            if source=='api_ninjas':revisions[8]['parent']=7
            else:revisions.append({'hour':3,'observed_hour':-1,'component':12.5})
            revisions.append({'hour':4,'aqi':42,'component':-100,'component_error':True})
            for index in range(len(revisions)):
                runs=fixture(root,revisions[:index+1],source);spark._lakehouse_input_files=[]
                inventory_path=root/'provider-manifests/inventory.json'
                inventory=json.loads(inventory_path.read_text());inventory['runs']=inventory['runs'][-1:]
                inventory_path.write_text(core.encoded(inventory))
                result=provider.ingest(spark,root,'frozen-provider-matrix',DAY,DAY+timedelta(days=1),policies,source)
                core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()));spark._lakehouse_input_files=None
                analytics.aggregate(spark,policies['period'])
                report['cases'][str(index)]=result
                print('AQ_PROVIDER_CASE '+core.encoded({'index':index,**result}),flush=True)
            activate(spark,policies,'provider-final-inventory')
            assert spark.table(core.table('fact_pollutant_iaqi')).where('value=12.5').count()>=1
            if source=='api_ninjas':
                assert spark.table(core.table('observation')).where('observed_at_utc IS NOT NULL').count()==0
                native=spark.table(core.table('fact_pollutant_measurement')).where("unit_verification_status='unverified'")
                assert native.count()>0 and native.where('value IS NOT NULL OR valid_samples<>0').count()==0
            else:
                assert spark.table(core.table('fact_pollutant_measurement')).count()==0
                assert all(r['applicability_profile']=='station_reference' for r in core.rows(spark,'series'))
            partial=[r for r in core.rows(spark,'observation') if r['time_start_utc'].replace(tzinfo=timezone.utc)==AT+timedelta(hours=4)]
            assert next(r for r in partial if r['metric']=='aqi')['value']==42.
            assert next(r for r in partial if r['metric']=='aqi')['quality_status']=='ok'
            rejected=next(r for r in partial if r['metric']=='iaqi_pm25')
            assert rejected['value'] is None and rejected['missing_reason']=='provider_invalid'
            report['partial_component_validation']=dict(overall_aqi_preserved=42.,rejected_component=None)
            before={name:core.snapshot(spark,core.table(name)) for name in ('observation','aqi_hourly','aqi_daily','metric_period')}
            inventory_path=root/'provider-manifests/inventory.json'
            empty=dict(version=1,source=source,scope_start=str(DAY),scope_end=str(DAY+timedelta(days=1)),runs=[],reporting_inventory=[],availability='no_finalized_runs',selection_verified=True,checked_at_utc='2024-03-01T00:00:00Z',source_selection_sha256=hashlib.sha256(b'[]').hexdigest())
            inventory_path.write_text(core.encoded(empty));spark._lakehouse_input_files=[]
            try:
                unavailable=provider.ingest(spark,root,'availability-fixture',DAY,DAY+timedelta(days=1),policies,source)
                assert source=='api_ninjas' and unavailable['availability']['observations_fabricated'] is False
                core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()))
                report['availability']=dict(status='PRESERVED_HISTORY_AND_RECORDED',result=unavailable)
            except ValueError as exc:
                assert source=='waqi' and 'Required finalized source unavailable' in str(exc)
                report['availability']=dict(status='REQUIRED_SOURCE_REJECTED',error=str(exc))
            finally:spark._lakehouse_input_files=None
            assert all(core.snapshot(spark,core.table(name))==pin for name,pin in before.items())
            # A corrected actual timestamp cannot silently leave the old identity
            # materialized. This unsupported source migration is rejected.
            if source=='waqi':
                moved=revisions+[{'hour':0,'minute':30,'parent':4}]
                fixture(root,moved,source);spark._lakehouse_input_files=[]
                try:provider.ingest(spark,root,'timestamp-fixture',DAY,DAY+timedelta(days=1),policies,source)
                except ValueError as exc:assert 'Cross-identity/timestamp' in str(exc)
                else:raise AssertionError('Unsafe timestamp supersession accepted')
                finally:spark._lakehouse_input_files=None
                assert all(core.snapshot(spark,core.table(name))==pin for name,pin in before.items())
                report['timestamp_migration']=dict(status='UNSUPPORTED_REJECTED_BEFORE_SILVER_WRITE')
            fixture(root,revisions+[{'hour':4,'operation':'withdraw'}],source);spark._lakehouse_input_files=[]
            try:provider.ingest(spark,root,'withdrawal-fixture',DAY,DAY+timedelta(days=1),policies,source)
            except ValueError as exc:assert 'Unsupported provider withdrawal' in str(exc)
            else:raise AssertionError('Uncontracted raw withdrawal accepted')
            finally:spark._lakehouse_input_files=None
            assert all(core.snapshot(spark,core.table(name))==pin for name,pin in before.items())
            report['raw_withdrawal']=dict(status='UNSUPPORTED_REJECTED_BEFORE_SILVER_WRITE')
            for name,case,message in ([('unknown_predecessor',{'hour':4,'unknown_parent':True},'Missing verified provider predecessor')]+([
                ('cross_point_supersession',{'hour':0,'latitude':12.2388,'longitude':109.1967,'parent':0},'Cross-identity/timestamp'),
                ('unknown_request_point',{'hour':4,'latitude':None},'Request coordinates required')
            ] if source=='api_ninjas' else [])):
                fixture(root,revisions+[case],source);spark._lakehouse_input_files=[]
                try:provider.ingest(spark,root,'unsupported-location-fixture',DAY,DAY+timedelta(days=1),policies,source)
                except ValueError as exc:assert message in str(exc),(name,str(exc))
                else:raise AssertionError('Unsafe source mutation accepted: '+name)
                finally:spark._lakehouse_input_files=None
                assert all(core.snapshot(spark,core.table(n))==pin for n,pin in before.items())
                report[name]=dict(status='REJECTED_BEFORE_SILVER_WRITE')
            # Retained rows cross the Spark/Python UTC boundary. Replaying all
            # raw evidence under a different processing batch must preserve
            # native component revision IDs and correctly replace quarantines.
            fixture(root,revisions,source)
            revisions_before={r['observation_id']:r['revision_id'] for r in core.rows(spark,'observation')}
            for replay_batch in ('independent-operational-replay','frozen-provider-matrix'):
                spark._lakehouse_input_files=[]
                provider.ingest(spark,root,replay_batch,DAY,DAY+timedelta(days=1),policies,source)
                core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()));spark._lakehouse_input_files=None
                assert {r['observation_id']:r['revision_id'] for r in core.rows(spark,'observation')}==revisions_before
            report['source_revision_replay']=dict(processing_batches=2,stable_source_revision_ids=True,retained_utc_component_matching=True)
            right_ns,right=create_namespace(spark,'provider_full');select(right)
            fixture(root,revisions,source)
            spark._lakehouse_input_files=[];provider.ingest(spark,root,'frozen-provider-matrix',DAY,DAY+timedelta(days=1),policies,source)
            core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()));spark._lakehouse_input_files=None
            analytics.aggregate(spark,policies['period']);activate(spark,policies,'provider-final-inventory')
            report['differences']=compare(spark,left,right,[n for n in core.SILVER+core.GOLD if n not in ('input_file','change_event')])
            report.update(namespaces=[ns,right_ns],final_equivalent=True,
                lineage_validation='All observation and Gold lineage columns are compared exactly; only append-only raw/audit histories differ')
        print('AQ_SOURCE_EQUIVALENCE '+core.encoded(report),flush=True)
    finally:spark.stop()

if __name__=='__main__':main()
