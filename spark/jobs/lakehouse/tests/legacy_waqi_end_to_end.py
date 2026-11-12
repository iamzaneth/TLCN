"""Exercise legacy WAQI ingestion and bridge with isolated local Iceberg."""
import hashlib
import re
import tempfile
from pathlib import Path
from pyspark.sql import SparkSession
import legacy_ingest
from legacy_local_fixture import batch as local_batch
legacy_ingest.ensure_batch = local_batch
from legacy_snapshots import WAQI_TABLES, capture
from legacy_waqi import prepare_pinned, materialize_pinned

with tempfile.TemporaryDirectory(prefix='legacy-waqi-end-to-end-') as tmp:
    root = Path(tmp); csv = root / 'Hanoi.csv'
    csv.write_text('date,pm25,aqi\n2025/1/1,42,51\n', encoding='utf8')
    sha = hashlib.sha256(csv.read_bytes()).hexdigest()
    spark = (SparkSession.builder.master('local[1]').appName('legacy-waqi-end-to-end')
        .config('spark.sql.catalog.nessie', 'org.apache.iceberg.spark.SparkCatalog')
        .config('spark.sql.catalog.nessie.type', 'hadoop')
        .config('spark.sql.catalog.nessie.warehouse', str(root / 'warehouse'))
        .config('spark.sql.shuffle.partitions', '2').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    try:
        spark.conf.unset('spark.sql.catalog.nessie.catalog-impl')
        spark.conf.unset('spark.sql.catalog.nessie.io-impl')
        legacy_ingest.mirror = lambda spark, dataset, batch, files: ('file://' + str(root),
            [('Hanoi.csv', 'csv', csv.stat().st_size, sha, csv.as_uri())])
        files = [dict(relative_file='Hanoi.csv', uri='s3a://lakehouse/bronze/test', sha256=sha, bytes=csv.stat().st_size)]
        result = legacy_ingest.ingest(spark, 'waqi/historical', 'a' * 64, files)
        manifest = capture(spark, WAQI_TABLES)
        records = [dict(relative_path='waqi/historical/Hanoi.csv', record=dict(dataset_id='waqi/historical', sha256=sha, file_id='file'))]
        locations, series, rows = prepare_pinned(spark, manifest, result['dataset_id'], records)
        assert len(locations) == len(series) == 1
        assert {r['metric']: r['value'] for r in rows} == {'iaqi_pm25': 42, 'aqi': 51}
        ddl = (Path('/opt/spark/work-dir/jobs/lakehouse/schema.sql')).read_text()
        ddl = re.sub(r"LOCATION\s+'s3a://[^']+'", '', ddl)
        for statement in ddl.split(';'):
            if ('CREATE NAMESPACE' in statement or any('nessie.' + name + ' (' in statement for name in (
                    'aq_silver.location', 'aq_silver.series', 'aq_silver.observation',
                    'aq_gold.fact_aqi_daily', 'aq_gold.stg_metric_period'))):
                spark.sql(statement)
        materialize_pinned(spark, manifest, result['dataset_id'], records)
        from analytics import native
        assert native(spark)['eligible_native_daily'] == 1
        daily = spark.table('nessie.aq_gold.fact_aqi_daily').collect()
        assert len(daily) == 1 and daily[0].value == 51
        from legacy_workflow import static_silver
        records[0]['record'].update(bronze_uri='s3a://lakehouse/bronze/test', bytes=csv.stat().st_size)
        contract={'build_id': 'test'}
        bridged=static_silver(spark,'waqi',contract,'a'*64,records)
        assert bridged['stations']==1 and 'legacy_waqi_snapshots' in contract
        print('LEGACY_WAQI_END_TO_END_PASSED', flush=True)
    finally:
        spark.stop()
