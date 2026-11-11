"""Executable raw CSV/provider matrix in empty, isolated Iceberg namespaces.

Run through scripts/run_acceptance_spark.py, which verifies isolation and holds
one whole-build lease. No source inputs are copied from Gold.
"""
from pathlib import Path
import sys,json,tempfile,time
from datetime import date,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parent))
from acceptance_support import create_namespace,select,activate,compare
import core


def main():
    spark=core.spark_session();policies=json.loads((core.HERE/'policies.json').read_text())
    report=dict(gate='INCOMPLETE',cases={},namespaces=[],excluded_operational_columns={},source='deterministic immutable CSV revisions')
    try:
        import sources,analytics
        left_ns,left=create_namespace(spark,'raw_incremental');report['namespaces'].append(left_ns);select(left)
        with tempfile.TemporaryDirectory(prefix='aq-raw-matrix-') as directory:
            root=Path(directory);folder=root/'waqi/historical';folder.mkdir(parents=True)
            path=folder/'station.csv';other=folder/'unaffected.csv'
            other.write_text('date,aqi,pm25\n2024/02/01,42,17\n')
            revisions=[
                ('first_ingestion','date,aqi,pm25\n2024/02/01,50,20\n'),
                ('unchanged_replay','date,aqi,pm25\n2024/02/01,50,20\n'),
                ('new_observation','date,aqi,pm25\n2024/02/01,50,20\n2024/02/03,60,25\n'),
                ('observation_correction','date,aqi,pm25\n2024/02/01,55,22\n2024/02/03,60,25\n'),
                ('component_only_correction','date,aqi,pm25\n2024/02/01,55,24\n2024/02/03,60,25\n'),
                ('overall_correction','date,aqi,pm25\n2024/02/01,58,24\n2024/02/03,60,25\n'),
                ('late_arrival','date,aqi,pm25\n2024/02/01,58,24\n2024/02/02,0,0\n2024/02/03,60,25\n'),
                ('timestamp_correction','date,aqi,pm25\n2024/02/01,58,24\n2024/02/02,0,0\n2024/03/01,60,25\n'),
                ('withdrawal','date,aqi,pm25\n2024/02/02,0,0\n2024/03/01,60,25\n'),
                ('metric_disappearance','date,aqi\n2024/02/02,0\n2024/03/01,60\n'),
                ('withdraw_last_eligible_day','date,aqi\n2024/02/02,\n2024/03/01,\n'),
                ('reinstatement','date,aqi,pm25\n2024/02/02,0,0\n2024/03/01,60,25\n'),
                ('duplicate_raw_replay','date,aqi,pm25\n2024/02/02,0,0\n2024/03/01,60,25\n'),
            ]
            for label,content in revisions:
                started=time.monotonic();path.write_text(content)
                replay_pins={n:core.snapshot(spark,core.table(n)) for n in ('observation','aqi_daily','aqi_period','metric_period','series','location')} if label in ('unchanged_replay','duplicate_raw_replay') else {}
                batch=core.identity('frozen-source',core.checksum(path),core.checksum(other))
                spark._lakehouse_input_files=[]
                result=sources.waqi(spark,root,batch)
                core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()));spark._lakehouse_input_files=None
                analytics.native(spark);analytics.aggregate(spark,policies['period'])
                # Assertions inspect actual persisted products, not expected
                # output fixtures used as pipeline inputs.
                sid=next(r['series_id'] for r in core.rows(spark,'series') if r['location_id']==core.identity('waqi/historical','station.csv'))
                daily=[r for r in core.rows(spark,'aqi_daily') if r['series_id']==sid]
                if label=='timestamp_correction':assert date(2024,2,3) not in {r['local_date'] for r in daily}
                if label=='metric_disappearance':assert not [r for r in core.rows(spark,'metric_period') if r['series_id']==sid]
                if label=='withdraw_last_eligible_day':assert all(r['value'] is None and r['valid_days']==0 for r in core.rows(spark,'aqi_period') if r['series_id']==sid)
                assert next(r for r in core.rows(spark,'aqi_daily') if r['series_id']!=sid)['value']==42.
                if replay_pins:assert all(core.snapshot(spark,core.table(n))==pin for n,pin in replay_pins.items()),'Raw replay rewrote unchanged scientific state'
                report['cases'][label]=dict(status='SOURCE_TO_AGGREGATES_PASSED',seconds=time.monotonic()-started,adapter=result)
                print('AQ_SOURCE_CASE '+core.encoded({'case':label,**report['cases'][label]}),flush=True)
            left_pub=activate(spark,policies,'final-frozen-inventory')
            # Fail at real source-processing boundaries, recover published
            # snapshots, then retry the same immutable raw source inventory.
            from unittest.mock import patch
            for index,phase in enumerate(('bronze','silver','activation')):
                content='date,aqi,pm25\n2024/02/02,0,0\n2024/03/01,'+str(61+index)+',25\n'
                path.write_text(content);batch=core.identity('frozen-source',core.checksum(path),core.checksum(other))
                before=core.current(spark)['publication_id'];spark._lakehouse_input_files=[]
                def ingest():
                    result=sources.waqi(spark,root,batch)
                    core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()));spark._lakehouse_input_files=None
                    return result
                try:
                    if phase=='bronze':
                        real=sources.bronze
                        def failing_archive(*args,**kwargs):
                            real(*args,**kwargs)
                            raise RuntimeError('Injected after original-source Bronze archive')
                        with patch.object(sources,'bronze',side_effect=failing_archive):ingest()
                    else:
                        ingest()
                        if phase=='silver':raise RuntimeError('Injected after Silver before Gold')
                        analytics.native(spark);analytics.aggregate(spark,policies['period'])
                        from dimensional import materialize
                        from run import validate
                        materialize(spark)
                        core.publication(spark,{'fixture':'failed'},policies,validate(spark),fail_before_pointer=True)
                except RuntimeError as exc:
                    assert 'Injected' in str(exc)
                else:raise AssertionError('Failure injection did not execute')
                assert core.current(spark)['publication_id']==before
                core.recover(spark);spark._lakehouse_input_files=[]
                ingest();analytics.native(spark);analytics.aggregate(spark,policies['period'])
                left_pub=activate(spark,policies,'final-frozen-inventory')
                report['cases']['failure_and_retry_'+('before_activation' if phase=='activation' else 'after_'+phase)]=dict(status='PASSED',pointer_unchanged_during_failure=True,retried_from_raw=True)
            emission_folder=root/'climate_trace/climate_trace_vietnam';emission_folder.mkdir(parents=True)
            emission_path=emission_folder/'reported.csv'
            emission_header='country,year,month,aggregation,source_id,sector,subsector,gas,emissionsQuantity,latitude,longitude,source_type\n'
            for label,total,removal,duplicate in [('emission_first',100,-10,False),('emission_correction',120,-15,False),('emission_duplicate',120,-15,True)]:
                total_row='VNM,2025,,totals,,,,co2,'+str(total)+',,,\n'
                source_row='VNM,2025,,source,removal-1,removals,land,co2,'+str(removal)+',10,105,removal\n'
                emission_path.write_text(emission_header+total_row+source_row+(total_row if duplicate else ''))
                spark._lakehouse_input_files=[];emission_result=sources.emissions(spark,root,'frozen-emission-fixture')
                core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()));spark._lakehouse_input_files=None
                left_pub=activate(spark,policies,'final-frozen-inventory')
                assert sorted(r['quantity'] for r in core.rows(spark,'fact_emission'))==sorted([float(total),float(removal)])
                assert all(r['unit'] is None for r in core.rows(spark,'fact_emission'))
                report['cases'][label]=dict(status='PASSED',signed_quantities_preserved=True,adapter=emission_result)
            right_ns,right=create_namespace(spark,'raw_full');report['namespaces'].append(right_ns);select(right)
            spark._lakehouse_input_files=[];sources.waqi(spark,root,batch);sources.emissions(spark,root,'frozen-emission-fixture')
            core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()));spark._lakehouse_input_files=None
            analytics.native(spark);analytics.aggregate(spark,policies['period'])
            full_pub=activate(spark,policies,'final-frozen-inventory')
            report['differences']=compare(spark,left,right,tuple(n for n in core.SILVER+core.GOLD if n not in ('input_file','change_event')))
            # Audit histories differ intentionally; final raw source identities
            # must be present on both sides, and manifest inventories must agree.
            left_files={r['file_id'] for r in [x.asDict() for x in spark.table(left['input_file']).collect()]}
            right_files={r.file_id for r in spark.table(right['input_file']).collect()}
            assert right_files.issubset(left_files)
            assert len(json.loads(left_pub['snapshots_json']))==len(json.loads(full_pub['snapshots_json']))==28
            report.update(final_raw_inventory_equivalent=True,publication_manifests_complete=True,
                audit_history_comparison='full final input IDs are a subset of immutable incremental history; change-event history is operational audit',
                snapshot_identity_comparison='independent snapshots intentionally differ')
        print('AQ_SOURCE_EQUIVALENCE '+core.encoded(report),flush=True)
    finally:spark.stop()

if __name__=='__main__':main()
