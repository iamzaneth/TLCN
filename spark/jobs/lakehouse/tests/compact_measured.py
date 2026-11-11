"""Explicit local measured compaction, with full content equality and new pins.

No expiration/deletion API; retained Lakehouse publications remain readable.
"""
import fcntl
import json
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import spark_session,bootstrap,recover,rows,table,snapshot,publication,encoded
with open('/tmp/tlcn-gold-writer.lock','w') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    spark=spark_session()
    try:
        bootstrap(spark);head=recover(spark)
        record=next(r for r in rows(spark,'publication') if r['publication_id']==head['publication_id'])
        results={}
        for name in ('observation','input_file','spatial_weight'):
            qualified=table(name);before=snapshot(spark,qualified)
            before_files=spark.table(qualified+'.files').count()
            start=time.monotonic()
            spark.sql("CALL nessie.system.rewrite_data_files(table => 'aq_silver."+name+"', options => map('target-file-size-bytes','67108864','min-input-files','5'))").collect()
            after=snapshot(spark,qualified)
            a=spark.read.option('snapshot-id',str(before)).table(qualified)
            b=spark.read.option('snapshot-id',str(after)).table(qualified)
            if a.exceptAll(b).limit(1).count() or b.exceptAll(a).limit(1).count():raise ValueError('Compaction changed canonical content')
            results[name]={'before_snapshot':before,'after_snapshot':after,'before_files':before_files,
                'after_files':spark.table(qualified+'.files').count(),'seconds':time.monotonic()-start,'content_diff':0}
        published=publication(spark,json.loads(record['inputs_json']),json.loads(record['policies_json']),{'compaction':results},operation='compact-local-verified')
        print('AQ_COMPACTION_VERIFIED '+encoded({'publication_id':published['publication_id'],'tables':results,'snapshot_expiration':False,'target_bytes':67108864}),flush=True)
    finally:spark.stop()
