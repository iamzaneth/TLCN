"""Read-only rebuild verification: exact schema, keys, relationships, pins, Bronze."""
import json
from core import SILVER,GOLD,current,table,validate_snapshot_pins,schema_contracts,spark_session,encoded
from run import validate
from dimensional import validate_relationships
from bronze import remote_sha256

if __name__ == '__main__':
    spark=spark_session()
    try:
        for qualified, schema in schema_contracts(spark).items():
            if spark.table(qualified).schema != schema:
                raise ValueError('Schema mismatch: '+qualified)
        head=current(spark)
        if not head:raise ValueError('No current publication: explicitly uninitialized')
        pins=validate_snapshot_pins(json.loads(head['snapshots_json']))
        reports=[]
        for qualified,pin in sorted(pins.items()):
            df=spark.read.option('snapshot-id',str(pin)).table(qualified)
            reports.append(dict(table=qualified,snapshot_id=pin,rows=df.count(),schema=df.schema.jsonValue()))
        counts=validate(spark)
        validate_relationships(spark)
        archives=0
        for record in spark.table(table('input_file')).collect():
            path=spark._jvm.org.apache.hadoop.fs.Path(record.bronze_uri)
            fs=path.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
            if fs.getFileStatus(path).getLen()!=record.bytes or remote_sha256(spark,fs,path)!=record.sha256:
                raise ValueError('Bronze checksum mismatch: '+record.file_id)
            archives+=1
        print('AQ_REBUILD_VERIFIED '+encoded(dict(publication_id=head['publication_id'],pin_count=len(pins),
            tables=reports,working_counts=counts,bronze_checksums_verified=archives,
            limitations=['API/browser checks external','full/incremental scenario matrix external','source inventory reconciliation external'])),flush=True)
    finally:spark.stop()
