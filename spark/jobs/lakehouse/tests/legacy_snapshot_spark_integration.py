"""Verify actual Iceberg snapshot pinning in a temporary local warehouse."""
import tempfile
from pyspark.sql import SparkSession
from legacy_snapshots import WAQI_TABLES, capture, read, bind_build, verify_build_snapshots

with tempfile.TemporaryDirectory(prefix='legacy-snapshot-test-') as warehouse:
    spark = (SparkSession.builder.master('local[1]').appName('legacy-snapshot-check')
        .config('spark.sql.catalog.nessie', 'org.apache.iceberg.spark.SparkCatalog')
        .config('spark.sql.catalog.nessie.type', 'hadoop')
        .config('spark.sql.catalog.nessie.warehouse', warehouse)
        .getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    try:
        spark.conf.unset('spark.sql.catalog.nessie.catalog-impl')
        spark.conf.unset('spark.sql.catalog.nessie.io-impl')
        spark.sql('CREATE NAMESPACE IF NOT EXISTS nessie.silver')
        for table in sorted(WAQI_TABLES):
            spark.sql('CREATE TABLE ' + table + ' (id INT) USING iceberg')
            spark.sql('INSERT INTO ' + table + ' VALUES (1)')
        manifest = capture(spark)
        target = sorted(WAQI_TABLES)[0]
        spark.sql('INSERT INTO ' + target + ' VALUES (2)')
        assert spark.table(target).count() == 2
        assert [r.id for r in read(spark, manifest, target).collect()] == [1]
        contract={'build_id':'snapshot-test'}
        bind_build(contract,manifest)
        # Expire only this temporary warehouse's old snapshot, then prove the
        # activation gate rejects an otherwise well-formed retained manifest.
        iceberg=spark._jvm.org.apache.iceberg.spark.Spark3Util.loadIcebergTable(spark._jsparkSession,target)
        iceberg.expireSnapshots().expireSnapshotId(manifest['snapshots'][target]).commit()
        try:verify_build_snapshots(spark,contract)
        except Exception as exc:
            assert 'snapshot' in str(exc).lower(),str(exc)
        else:raise AssertionError('Expired legacy snapshot accepted')
        print('LEGACY_SNAPSHOT_SPARK_INTEGRATION_PASSED', flush=True)
    finally:
        spark.stop()
