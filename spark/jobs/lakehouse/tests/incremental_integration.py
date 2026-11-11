"""Isolated real-data replay/withdrawal/empty-scope and layout benchmark.

Never publishes or changes source/canonical tables. No deletion/expiry cleanup.
"""
import json
from pathlib import Path
import sys,time,uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import spark_session,encoded,snapshot
from incremental import reconcile
from pyspark.sql import functions as F

spark=spark_session()
try:
    inventory=json.loads(Path(sys.argv[1]).read_text())
    namespace='aq_benchmark_'+uuid.uuid4().hex[:10]
    spark.sql('CREATE NAMESPACE nessie.'+namespace)
    original=next(q for q in inventory['pins'] if q.endswith('.fact_aqi_daily'))
    pin=inventory['pins'][original]['snapshot']
    source=spark.read.option('snapshot-id',str(pin)).table(original).cache()
    source.count()
    columns=source.columns;keys=['series_id','local_date']
    def create(label,frame,partition='months(local_date)',parts=8):
        qualified='nessie.'+namespace+'.'+label
        ddl=frame._jdf.schema().toDDL()
        spark.sql('CREATE TABLE '+qualified+' ('+ddl+') USING iceberg '+
            ('PARTITIONED BY ('+partition+') ' if partition else '')+
            "LOCATION 's3a://lakehouse/benchmarks/"+namespace+'/'+label+"' TBLPROPERTIES ('format-version'='2')")
        start=time.monotonic()
        frame.repartition(parts).writeTo(qualified).append()
        return qualified,time.monotonic()-start
    def files(q):
        return {**spark.table(q+'.files').agg(F.count('*').alias('files'),F.sum('file_size_in_bytes').alias('bytes')).first().asDict(),
                'manifests':spark.table(q+'.manifests').count(),'snapshots':spark.table(q+'.snapshots').count()}
    target,initial_seconds=create('incremental',source)
    report=dict(namespace=namespace,source=original,source_snapshot=pin,rows=source.count(),cases={},layouts={})
    desired=source
    picked=source.where('value IS NOT NULL').orderBy(*keys).first()
    match=(F.col('series_id')==picked.series_id)&(F.col('local_date')==picked.local_date)
    def check(label,frame,scope=None):
        before=snapshot(spark,target);before_files=files(target)
        result=reconcile(spark,target,frame,keys,scope)
        after=snapshot(spark,target);actual=spark.table(target)
        expected=frame if scope is None else actual.where(~scope).unionByName(frame)
        missing=expected.exceptAll(actual).count();extra=actual.exceptAll(expected).count()
        assert missing==extra==0,(label,missing,extra)
        if result['unchanged']:assert before==after,'No-change created a new snapshot'
        report['cases'][label]=dict(**result,before_snapshot=before,after_snapshot=after,
             before_files=before_files,after_files=files(target),missing=missing,extra=extra)
    check('unchanged_input',desired)
    desired=source.withColumn('value',F.when(match,F.col('value')+0.25).otherwise(F.col('value'))).cache();desired.count()
    check('source_correction',desired)
    check('correction_replay',desired)
    # A hard withdrawal must remove the fact, including a value that existed.
    desired=desired.where(~match).cache();desired.count()
    check('withdrawal',desired)
    check('withdrawal_replay',desired)
    check('late_arrival_reinstatement',source)
    # Empty scope clears only one series; no accidental full-table replacement.
    scope=F.col('series_id')==picked.series_id
    before_other=spark.table(target).where(~scope).cache();before_other.count()
    check('empty_series_scope',source.limit(0),scope)
    assert before_other.exceptAll(spark.table(target)).count()==0
    check('full_rebuild_replay',source)
    # Comparable immutable content, transforms and generated small-file layout.
    for label,partition,parts in [('small_files','months(local_date)',8),('coalesced','months(local_date)',1),('year_partition','years(local_date)',1),('unpartitioned','',1)]:
        q,seconds=create(label,source,partition,parts)
        assert source.exceptAll(spark.table(q)).count()==spark.table(q).exceptAll(source).count()==0
        report['layouts'][label]=dict(table=q,write_seconds=seconds,**files(q),content_diff=0)
    q=report['layouts']['small_files']['table'];before=files(q);start=time.monotonic()
    spark.sql("CALL nessie.system.rewrite_data_files(table => '"+q[len('nessie.') :]+"', options => map('target-file-size-bytes','67108864','min-input-files','2'))").collect()
    assert source.exceptAll(spark.table(q)).count()==spark.table(q).exceptAll(source).count()==0
    report['compaction']=dict(table=q,before=before,after=files(q),seconds=time.monotonic()-start,content_diff=0)
    # Full overwrite baseline with identical source and one changed value.
    q,_=create('full_overwrite',source)
    changed=source.withColumn('value',F.when(match,F.col('value')+0.25).otherwise(F.col('value')))
    before=files(q);start=time.monotonic();changed.writeTo(q).overwrite(F.lit(True))
    report['full_overwrite']=dict(seconds=time.monotonic()-start,before=before,after=files(q),rows=source.count())
    report['source_snapshot_after']=snapshot(spark,original)
    report['publication_modified']=False;report['snapshots_expired']=False
    print('AQ_INCREMENTAL_BENCHMARK '+encoded(report),flush=True)
finally:spark.stop()
