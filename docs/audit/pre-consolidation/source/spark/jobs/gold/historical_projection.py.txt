"""Canonical daily read model. Run under the Gold single-writer lock.

Immutable timeline-keyed manifests pin complete snapshots. Rebuild only months
whose canonical segment identity changed; partition replacement removes deletions.
No snapshot expiration, source mutation, or release rewriting.
"""
import json
from datetime import datetime, timedelta, timezone
from timeline import unpack_manifest


def month_scopes(segments):
    scopes={}
    vn=timezone(timedelta(hours=7))
    for s in segments:
        a=datetime.fromisoformat(s['start'].replace('Z','+00:00')).astimezone(vn).date().replace(day=1)
        end=datetime.fromisoformat(s['end'].replace('Z','+00:00')).astimezone(vn).date()
        while a<end:
            b=(a.replace(day=28)+timedelta(days=4)).replace(day=1)
            scopes[a.isoformat()]=(a,b);a=b
    return scopes


def changed_months(previous, current):
    old={json.dumps(s,sort_keys=True):s for s in previous}
    new={json.dumps(s,sort_keys=True):s for s in current}
    return month_scopes([old[k] for k in old.keys()-new.keys()]+[new[k] for k in new.keys()-old.keys()])


def materialize(spark,prefix,record,previous=None):
    from runtime import snapshot
    from pyspark.sql import functions as F
    manifest=unpack_manifest(json.loads(record['manifest_json']))
    segments=manifest['segments']
    prior=json.loads(previous['source_manifest_json'])['segments'] if previous else []
    scopes=changed_months(prior,segments)
    table=prefix+'serve_air_quality_daily'
    if not spark.catalog.tableExists(table):
        spark.sql('CREATE TABLE '+table+' USING iceberg PARTITIONED BY (months(aqi_date_local)) '
                  "TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd') AS "
                  "SELECT *,cast(NULL AS STRING) compatibility_id FROM "+prefix+'mart_air_quality_daily WHERE false')
    elif previous:
        # Recover abandoned staging writes using retained prior committed snapshot.
        pinned=int(json.loads(previous['snapshots_json'])['serve_air_quality_daily'])
        if snapshot(spark,table)!=pinned:
            schema=prefix.split('.')[1]
            spark.sql("CALL nessie.system.rollback_to_snapshot('"+schema+".serve_air_quality_daily',"+str(pinned)+')')
    elif spark.table(table).limit(1).count():
        # No registry means these are unpublished staging rows from a failed initial build.
        spark.sql('DELETE FROM '+table)
    # Only affected months are rewritten. Empty partitions require explicit DELETE.
    for _,(lower,upper) in sorted(scopes.items()):
        frames=[]
        for s in segments:
            if s.get('withdrawn'):continue
            vn=timezone(timedelta(hours=7))
            a=datetime.fromisoformat(s['start'].replace('Z','+00:00')).astimezone(vn)
            b=datetime.fromisoformat(s['end'].replace('Z','+00:00')).astimezone(vn)
            if any(x.hour or x.minute or x.second or x.microsecond for x in (a,b)):
                raise ValueError('Projection requires complete local-day timeline scopes')
            lo,hi=max(lower,a.date()),min(upper,b.date())
            if lo>=hi:continue
            pinned=s['snapshots']['mart_air_quality_daily']
            frame=spark.read.option('snapshot-id',str(int(pinned))).table(prefix+'mart_air_quality_daily')
            frames.append(frame.filter((F.col('release_id')==s['release_id']) &
                (F.col('aqi_date_local')>=F.lit(lo)) & (F.col('aqi_date_local')<F.lit(hi)))
                .withColumn('compatibility_id',F.lit(s['compatibility_id'])))
        frame=None
        for f in frames:frame=f if frame is None else frame.unionByName(f)
        if frame is not None:
            keys=['compatibility_id','series_id','aqi_date_local','pollutant','aqi_method_version','applicability_profile']
            if frame.groupBy(*keys).count().filter('count>1').limit(1).count():raise ValueError('Duplicate canonical projection')
        spark.sql("DELETE FROM "+table+" WHERE aqi_date_local>=DATE '"+str(lower)+"' AND aqi_date_local<DATE '"+str(upper)+"'")
        if frame is not None:
            frame.writeTo(table).append()
            written=spark.table(table).filter((F.col('aqi_date_local')>=F.lit(lower)) & (F.col('aqi_date_local')<F.lit(upper)))
            if written.count()!=frame.count():raise ValueError('Projection row count differs from canonical input')
    pinned=snapshot(spark,table)
    if pinned is None:raise ValueError('No projection snapshot available')
    return dict(timeline_id=record['timeline_id'],channel=record['channel'],
        snapshots_json=json.dumps({'serve_air_quality_daily':pinned}),
        source_manifest_json=json.dumps(manifest,sort_keys=True),
        built_at=datetime.now(timezone.utc))


def main():
    import argparse,fcntl
    from runtime import spark_session,bootstrap,identifier
    from publication import current
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--schema',required=True,type=identifier)
    p.add_argument('--channel',default='air_quality',type=identifier)
    p.add_argument('--schema-sql',default='/opt/spark/work-dir/lakehouse/gold/gold.sql')
    args=p.parse_args()
    with open('/tmp/tlcn-gold-writer.lock','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        spark=spark_session()
        try:
            bootstrap(spark,args.schema,args.schema_sql)
            prefix='nessie.'+args.schema+'.'
            record=current(spark,prefix,args.channel)
            if not record:raise ValueError('No published timeline')
            registry=prefix+'gold_serving_manifest'
            if spark.table(registry).filter("timeline_id='"+record['timeline_id']+"'").count():return
            old=spark.table(registry).filter("channel='"+args.channel+"'").orderBy('built_at',ascending=False).limit(1).collect()
            result=materialize(spark,prefix,record,old[0].asDict() if old else None)
            # One append publishes the complete serving identity, after validation.
            spark.createDataFrame([result],spark.table(registry).schema).writeTo(registry).append()
            print('GOLD_SERVING_PUBLISHED '+json.dumps(result,default=str))
        finally:spark.stop()

if __name__=='__main__':main()
