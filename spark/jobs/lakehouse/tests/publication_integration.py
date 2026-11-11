"""Local AQ Lakehouse failure/recovery/rollback rehearsal on real published pins.

A staged one-row edit is never published. Original source archives are untouched.
All readers continue resolving current pinned snapshots throughout the failure.
"""
import fcntl
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import spark_session,current,table,rows,publication,recover,restore,snapshot,encoded

with open('/tmp/tlcn-gold-writer.lock','w') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    spark=spark_session()
    try:
        old=current(spark)
        if not old:raise ValueError('Real Lakehouse publication required')
        records=rows(spark,'publication');latest=next(r for r in records if r['publication_id']==old['publication_id'])
        eligible=[r for r in records if r['publication_id']!=old['publication_id'] and json.loads(r['validation_json']).get('_activation_eligible',True) and not r['operation'].startswith('stage:')]
        if not eligible:
            # A fresh canonical catalog has one eligible publication. Register
            # a separately validated same-content rollback target, then restore
            # the starting pointer before probing failures.
            from dimensional import validate_relationships
            from run import validate
            validate_relationships(spark)
            alias=publication(spark,json.loads(latest['inputs_json']),json.loads(latest['policies_json']),validate(spark),operation='rollback_rehearsal_target')
            restore(spark,old['publication_id'])
            records=rows(spark,'publication')
        pins=json.loads(old['snapshots_json'])
        target=spark.read.option('snapshot-id',str(pins[table('aqi_hourly')])).table(table('aqi_hourly')).where('value IS NOT NULL').first()
        if target is None:raise ValueError('Real hourly sample required')
        spark.sql("UPDATE "+table('aqi_hourly')+" SET value=value+1 WHERE series_id='"+target.series_id+"' AND hour_start_utc=TIMESTAMP '"+str(target.hour_start_utc)+"'")
        try:publication(spark,json.loads(latest['inputs_json']),json.loads(latest['policies_json']),{'failure_probe_only':True},operation='failure_probe',fail_before_pointer=True)
        except RuntimeError:pass
        else:raise AssertionError('Failure hook missing')
        assert current(spark)['publication_id']==old['publication_id']
        failed=sorted([r for r in rows(spark,'publication') if r['operation']=='failure_probe'],key=lambda r:r['published_at'])[-1]
        try:restore(spark,failed['publication_id'])
        except ValueError:pass
        else:raise AssertionError('Failed stage became a rollback target')
        visible=spark.read.option('snapshot-id',str(pins[table('aqi_hourly')])).table(table('aqi_hourly')).where("series_id='"+target.series_id+"'").where('hour_start_utc = TIMESTAMP \''+str(target.hour_start_utc)+'\'').first()
        assert visible.value==target.value
        recover(spark)
        assert snapshot(spark,table('aqi_hourly'))==pins[table('aqi_hourly')]
        candidates=[r for r in records if r['publication_id']!=old['publication_id'] and json.loads(r['validation_json']).get('_activation_eligible',True) and not r['operation'].startswith('stage:')]
        previous=sorted(candidates,key=lambda r:r['published_at'])[-1]
        restore(spark,previous['publication_id'])
        assert json.loads(current(spark)['snapshots_json'])==json.loads(previous['snapshots_json'])
        restore(spark,old['publication_id'])
        assert current(spark)['publication_id']==old['publication_id']
        print('AQ_PUBLICATION_VALIDATED '+encoded({'latest':old['publication_id'],'rollback_tested':previous['publication_id'],
            'failed_publication':failed['publication_id'],'failure_invisible':True,'unpublished_heads_recovered':True,'latest_restored':True}),flush=True)
    finally:spark.stop()
