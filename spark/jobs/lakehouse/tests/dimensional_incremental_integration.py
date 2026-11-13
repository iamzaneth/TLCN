"""Full projection versus incremental replay against an isolated real publication.

Every Silver/Gold table is a physically isolated copy with fresh snapshots.
No current pointer, source catalog or operational record is mutated.
"""
import json,sys,time,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import core
from pyspark.sql import functions as F
spark=core.spark_session()
try:
    head=core.current(spark)
    pins=json.loads(head['snapshots_json'])
    namespace='aq_equivalence_'+uuid.uuid4().hex[:10]
    spark.sql('CREATE NAMESPACE nessie.'+namespace)
    original={n:core.table(n) for n in core.SILVER+core.GOLD}
    isolated={n:'nessie.'+namespace+'.'+('s_' if n in core.SILVER else 'g_')+core.PHYSICAL.get(n,n) for n in original}
    for n,q in isolated.items():
        frame=spark.read.option('snapshot-id',str(pins[original[n]])).table(original[n])
        spark.sql('CREATE TABLE '+q+' ('+frame._jdf.schema().toDDL()+") USING iceberg LOCATION 's3a://lakehouse/benchmarks/"+namespace+'/'+q.rsplit('.',1)[1]+"' TBLPROPERTIES ('format-version'='2')")
        frame.writeTo(q).append()
    core.table=lambda n:isolated[n]
    from dimensional import materialize
    from analytics import aggregate,metric_aggregates
    from run import validate
    report=dict(namespace=namespace,source_publication=head['publication_id'],cases={})
    started=time.monotonic();materialize(spark,full_reference=True)
    report['initial_full_seconds']=time.monotonic()-started
    output=core.DIMENSIONS+core.DOMAIN_FACTS
    provider=spark.table(isolated['series']).where("dataset_id='waqi/live'").select('series_id').first().series_id
    # A formerly present IAQI metric disappears, another changes its value.
    stage=spark.table(isolated['metric_period'])
    sample=stage.where((F.col('series_id')==provider)&(F.col('value').isNotNull())).orderBy('period_start_utc','metric').first()
    scope=(F.col('series_id')==provider)&(F.col('metric')==sample.metric)&(F.col('period_start_utc')==sample.period_start_utc)
    spark.sql('DELETE FROM '+isolated['metric_period']+" WHERE series_id='"+provider+"' AND metric='"+sample.metric+"' AND period_start_utc=TIMESTAMP '"+str(sample.period_start_utc)+"'")
    def compare(label,work,affected,window=None):
        started=time.monotonic();changes=materialize(spark,work,affected,cams_window=window)
        elapsed=time.monotonic()-started
        incremental={n:core.snapshot(spark,isolated[n]) for n in output}
        replay=materialize(spark,work,affected,cams_window=window)
        assert all(core.snapshot(spark,isolated[n])==pin for n,pin in incremental.items()),'Replay rewrote unchanged projection'
        full_start=time.monotonic();materialize(spark,full_reference=True);full_seconds=time.monotonic()-full_start
        differences={}
        for n,pin in incremental.items():
            a=spark.read.option('snapshot-id',str(pin)).table(isolated[n]);b=spark.table(isolated[n])
            missing=a.exceptAll(b).count();extra=b.exceptAll(a).count()
            assert missing==extra==0,(label,n,missing,extra)
            differences[n]=dict(missing=missing,extra=extra)
        report['cases'][label]=dict(incremental_seconds=elapsed,full_seconds=full_seconds,changes=changes,
             replay_no_snapshots=True,differences=differences)
    compare('provider_metric_disappearance',['providers'],[provider])
    cams_ids=[r.series_id for r in spark.table(isolated['series']).where("dataset_id='CAMS/EAC4'").select('series_id').collect()]
    cams_row=spark.table(isolated['metric_period']).where(
        (F.col('series_id').isin(cams_ids)) & (F.col('granularity')=='hourly')).select('series_id','metric','period_start_utc').first()
    if cams_row:
        from datetime import timedelta,timezone
        from zoneinfo import ZoneInfo
        day=cams_row.period_start_utc.replace(tzinfo=timezone.utc).astimezone(ZoneInfo('Asia/Ho_Chi_Minh')).date()
        spark.sql('DELETE FROM '+isolated['metric_period']+" WHERE series_id='"+cams_row.series_id+
                  "' AND metric='"+cams_row.metric+"' AND granularity='hourly' AND period_start_utc=TIMESTAMP '"+
                  str(cams_row.period_start_utc)+"'")
        compare('cams_chunk_hourly_deletion',['cams'],cams_ids,(day,day+timedelta(days=1)))
    # Climate TRACE correction must not rewrite unrelated AQI/measurement facts.
    row=spark.table(isolated['emission']).where('quantity IS NOT NULL').first()
    spark.sql('UPDATE '+isolated['emission']+' SET quantity=quantity+1 WHERE record_id=\''+row.record_id+"'")
    compare('emission_correction',['emissions'],[])
    # Verify empty explicitly affected period scope does not scan all series.
    sid=provider
    year=spark.table(isolated['aqi_daily']).where(F.col('series_id')==sid).selectExpr('year(local_date) year').first().year
    spark.sql('DELETE FROM '+isolated['aqi_daily']+" WHERE series_id='"+sid+"' AND year(local_date)="+str(year))
    policies=json.loads((core.HERE/'policies.json').read_text())
    incremental=aggregate(spark,policies['period'],[sid],[year])
    pin=core.snapshot(spark,isolated['aqi_period'])
    aggregate(spark,policies['period'])
    a=spark.read.option('snapshot-id',str(pin)).table(isolated['aqi_period']);b=spark.table(isolated['aqi_period'])
    assert a.exceptAll(b).count()==b.exceptAll(a).count()==0
    report['cases']['withdrawn_last_daily_period']=dict(changes=incremental,missing=0,extra=0)
    report['counts']=validate(spark)
    report['publication_modified']=False
    print('AQ_DIMENSIONAL_EQUIVALENCE '+core.encoded(report),flush=True)
finally:spark.stop()
