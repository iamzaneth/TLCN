"""One bounded, source-backed timing job in a fresh private catalog.

No DAG is triggered. CAMS is a pre-cut archive; other static sources are real.
Emit each timing immediately so failed runs retain useful measurements.
"""
import argparse
from datetime import date,timedelta
import json
import os
from pathlib import Path
import time
import resource
import core

p=argparse.ArgumentParser()
p.add_argument('--days',type=int,choices=(14,28),required=True)
p.add_argument('--cams-only',action='store_true',help='Measure CAMS scaling after loading real geography; do not repeat the static-source benchmark')
a=p.parse_args()
if not os.environ.get('AQ_LEGACY_ACCEPTANCE_PROJECT','').startswith('aq-legacy-acceptance-'):
    raise ValueError('Private acceptance project required')
root=Path('/opt/spark/work-dir/landing');start=date(2003,1,2);end=start+timedelta(days=a.days)
measurements={};began=time.monotonic()
def timed(name,fn):
    clock=time.monotonic();value=fn()
    item=dict(seconds=time.monotonic()-clock,result=value)
    measurements[name]=item
    print('AQ_TIMING_STAGE '+core.encoded(dict(stage=name,**item)),flush=True)
    return value
spark=None
try:
    # Honor spark-submit --master so timing different thread counts is real.
    clock=time.monotonic();spark=core.spark_session()
    # Apply the experiment's session setting after runtime's fixed default,
    # before any measured SQL. Production runtime defaults stay unchanged.
    requested_partitions=os.getenv('AQ_TIMING_SHUFFLE_PARTITIONS')
    if requested_partitions is not None:
        if requested_partitions not in ('2','4','8'):raise ValueError('Unsupported timing shuffle partition count')
        spark.conf.set('spark.sql.shuffle.partitions',requested_partitions)
    effective_config=dict(master=spark.sparkContext.master,default_parallelism=spark.sparkContext.defaultParallelism,
        shuffle_partitions=int(spark.conf.get('spark.sql.shuffle.partitions')),
        driver_memory=spark.sparkContext.getConf().get('spark.driver.memory'))
    expected_threads=os.getenv('AQ_TIMING_THREADS')
    if expected_threads and effective_config['master']!='local['+expected_threads+']':
        raise ValueError('Effective Spark master differs from requested timing configuration')
    if requested_partitions and effective_config['shuffle_partitions']!=int(requested_partitions):
        raise ValueError('Effective shuffle partitions differ from requested timing configuration')
    print('AQ_TIMING_CONFIG '+core.encoded(effective_config),flush=True)
    measurements['spark_session']=dict(seconds=time.monotonic()-clock,result='created')
    print('AQ_TIMING_STAGE '+core.encoded(dict(stage='spark_session',**measurements['spark_session'])),flush=True)
    import cams,analytics,legacy_workflow,dimensional
    from static_staging import archive_sources
    from run import source_paths,DATASET,validate
    timed('schema_setup',lambda:core.bootstrap(spark))
    policies=json.loads((core.HERE/'policies.json').read_text())
    batch=core.identity('bounded-timing',os.environ['AQ_LEGACY_ACCEPTANCE_PROJECT'],a.days)
    contract={'build_id':batch};spark._lakehouse_input_files=[]
    archives={}
    static_sources=() if a.cams_only else ('reference_admin','geography','waqi','emissions')
    if a.cams_only:
        import sources
        timed('geography_setup',lambda:sources.geography(spark,root,batch))
    for source in static_sources:
        def bronze(source=source):
            paths=source_paths(root,source,legacy_silver=True)
            archives[source]=archive_sources(spark,root,DATASET[source],paths,batch)
            return dict(files=len(paths),bytes=sum(f.stat().st_size for f in paths))
        timed('bronze_'+source,bronze)
    bronze=timed('bronze_cams',lambda:cams.stage_bronze(spark,root,batch,start,end))
    metadata=json.loads((root/DATASET['geography']/'json/vn_provinces_metadata.json').read_text())
    for source in static_sources:
        timed('silver_'+source,lambda source=source:legacy_workflow.static_silver(
            spark,source,contract,batch,archives[source],metadata if source=='geography' else None))
    silver=timed('silver_cams',lambda:legacy_workflow.cams_silver(spark,contract,batch,bronze['slices'],start,end))
    timed('register_input_files',lambda:core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values())))
    def native():
        analytics.native(spark);analytics.aggregate(spark,policies['period']);analytics.metric_aggregates(spark)
        return dimensional.materialize(spark)
    timed('gold_native',native)
    for offset in range(0,a.days,14):
        lo=start+timedelta(days=offset);hi=min(end,lo+timedelta(days=14))
        def gold(lo=lo,hi=hi):
            result=legacy_workflow.cams_gold(spark,contract,{'result':silver},bronze,lo,hi,policies)
            analytics.aggregate(spark,policies['period']);analytics.metric_aggregates(spark)
            result['dimensional']=dimensional.materialize(spark)
            result['validation']=validate(spark)
            return result
        timed('gold_chunk_'+str(offset//14+1),gold)
    timed('publication',lambda:core.publication(spark,{'timing_days':a.days},policies,validate(spark))['publication_id'])
    storage={}
    for name in core.SILVER+core.GOLD:
        storage[name]=spark.table(core.table(name)+'.files').selectExpr('count(*) files','coalesce(sum(file_size_in_bytes),0) bytes').first().asDict()
    print('AQ_TIMING_COMPLETE '+core.encoded(dict(days=a.days,cams_only=a.cams_only,effective_config=effective_config,measurements=measurements,
        total_seconds=time.monotonic()-began,python_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        storage=storage,legacy_cube_rows=spark.table('nessie.silver.cams_cube_standard').count(),
        legacy_metadata_rows=spark.table('nessie.silver.cams_message_metadata').count(),retained=True)),flush=True)
except Exception as exc:
    print('AQ_TIMING_FAILED '+core.encoded(dict(error=str(exc),measurements=measurements,
        elapsed_seconds=time.monotonic()-began)),flush=True)
    raise
finally:
    if spark is not None:spark.stop()
