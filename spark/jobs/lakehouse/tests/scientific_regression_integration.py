"""Recovered unequal-sample and coincident-wind aggregate assertions on Spark."""
from pathlib import Path
import sys,json,math
from datetime import datetime,timedelta,timezone
sys.path.insert(0,str(Path(__file__).resolve().parent))
from acceptance_support import create_namespace,select
import core


def main():
    spark=core.spark_session()
    try:
        import analytics
        ns,tables=create_namespace(spark,'scientific_recovery');select(tables)
        at=datetime(2024,2,1,17,tzinfo=timezone.utc);rows=[]
        for offset,value in [(0,10.),(24,20.),(25,20.),(26,20.)]:
            rows.append(dict(series_id='s',metric='t2m',granularity='hourly',period_start_utc=at+timedelta(hours=offset),period_end_utc=at+timedelta(hours=offset+1),value=value,unit='degC',sum_value=value,valid_samples=1,expected_samples=1,minimum=value,maximum=value,quality_status='ok',aggregation_policy='instantaneous_model_value',lineage_json='{}'))
        for offset,u,v in [(0,3.,4.),(24,-3.,-4.),(25,9.,None)]:
            for metric,value in [('u10',u),('v10',v)]:
                rows.append(dict(series_id='s',metric=metric,granularity='hourly',period_start_utc=at+timedelta(hours=offset),period_end_utc=at+timedelta(hours=offset+1),value=value,unit='m/s',sum_value=value,valid_samples=int(value is not None),expected_samples=1,minimum=value,maximum=value,quality_status='ok' if value is not None else 'missing',aggregation_policy='instantaneous_model_value',lineage_json=core.encoded({'wind_earth_relative':True,'grid':'g'})))
        core.upsert(spark,'metric_period',rows);analytics.metric_aggregates(spark,['s'],[2024])
        output=core.rows(spark,'metric_period');month=next(r for r in output if r['metric']=='t2m' and r['granularity']=='monthly')
        assert month['sum_value']==70. and month['valid_samples']==4 and month['value']==17.5 and month['expected_samples']==696
        wind={r['metric']:r for r in output if r['granularity']=='monthly' and r['metric'].startswith('wind_')}
        assert wind['wind_vector_speed']['value']==0. and wind['wind_vector_speed']['valid_samples']==2
        assert wind['wind_from_direction']['value'] is None
        # Replay must preserve the physical data snapshot exactly.
        pin=core.snapshot(spark,core.table('metric_period'));analytics.metric_aggregates(spark,['s'],[2024])
        assert core.snapshot(spark,core.table('metric_period'))==pin
        # Duplicate source keys are rejected before a write.
        try:core.upsert(spark,'metric_period',[rows[0],rows[0]])
        except ValueError as exc:assert 'Duplicate' in str(exc)
        else:raise AssertionError('Duplicate logical key accepted')
        assert core.snapshot(spark,core.table('metric_period'))==pin
        print('AQ_SCIENTIFIC_RECOVERY '+core.encoded(dict(namespace=ns,monthly_value=month['value'],valid_samples=4,expected_samples=696,wind_paired_samples=2,calm_direction=None,replay_snapshot_unchanged=True,duplicate_rejected_before_write=True)),flush=True)
    finally:spark.stop()

if __name__=='__main__':main()
