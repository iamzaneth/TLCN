"""Exercise legacy Climate TRACE ingestion to Gold staging in isolated Iceberg."""
import hashlib
import re
import tempfile
from pathlib import Path
from pyspark.sql import SparkSession
import legacy_ingest
from legacy_local_fixture import batch as local_batch
legacy_ingest.ensure_batch = local_batch
from legacy_snapshots import EMISSION_TABLES, capture
from legacy_emissions import materialize_pinned

with tempfile.TemporaryDirectory(prefix='legacy-emissions-e2e-') as tmp:
    root = Path(tmp)
    source = {
        'aggregate.csv': 'country,aggregation,year,data_month,gas,sector,subsector,emissionsQuantity\nVNM,totals,2024,2024-02,co2,,,-3.5\n',
        'sources.csv': 'source_id,country,year,gas,latitude,longitude,sector,subsector,source_type,annual_emissions_quantity\n123,VNM,2024,co2,10,105,power,electricity,point-source,7\n',
    }
    files=[]; metadata=[]; records=[]
    for name, text in source.items():
        path=root/name; path.write_text(text, encoding='utf8'); sha=hashlib.sha256(path.read_bytes()).hexdigest()
        files.append(dict(relative_file=name, uri='s3a://lakehouse/bronze/test', sha256=sha, bytes=path.stat().st_size))
        metadata.append((name, 'csv', path.stat().st_size, sha, path.as_uri()))
        records.append(dict(relative_path='climate_trace/climate_trace_vietnam/'+name,
            record=dict(dataset_id='climate_trace/climate_trace_vietnam', sha256=sha, file_id='file-'+name)))
    spark=(SparkSession.builder.master('local[1]').appName('legacy-emissions-e2e')
        .config('spark.sql.catalog.nessie','org.apache.iceberg.spark.SparkCatalog')
        .config('spark.sql.catalog.nessie.type','hadoop')
        .config('spark.sql.catalog.nessie.warehouse',str(root/'warehouse'))
        .config('spark.sql.shuffle.partitions','2').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    try:
        spark.conf.unset('spark.sql.catalog.nessie.catalog-impl'); spark.conf.unset('spark.sql.catalog.nessie.io-impl')
        legacy_ingest.mirror=lambda spark,dataset,batch,files: ('file://'+str(root),metadata)
        result=legacy_ingest.ingest(spark,'climate_trace/climate_trace_vietnam','b'*64,files)
        manifest=capture(spark,EMISSION_TABLES)
        ddl=Path('/opt/spark/work-dir/jobs/lakehouse/schema.sql').read_text()
        ddl=re.sub(r"LOCATION\s+'s3a://[^']+'",'',ddl)
        for statement in ddl.split(';'):
            if 'CREATE NAMESPACE' in statement or 'nessie.aq_silver.emission (' in statement:
                spark.sql(statement)
        summary=materialize_pinned(spark,manifest,result['dataset_id'],records,'batch')
        assert summary['records']==2
        rows=spark.table('nessie.aq_silver.emission').collect()
        assert sorted(r.quantity for r in rows)==[-3.5,7.0]
        print('LEGACY_EMISSIONS_END_TO_END_PASSED',flush=True)
    finally:
        spark.stop()
