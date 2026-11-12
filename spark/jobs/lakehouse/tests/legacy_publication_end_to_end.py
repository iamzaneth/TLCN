"""Isolated Iceberg test for legacy snapshot contracts and publication."""
import re, tempfile
from pathlib import Path
from pyspark.sql import SparkSession
import core
from legacy_snapshots import WAQI_TABLES, bind_build, capture, verify_build_snapshots

with tempfile.TemporaryDirectory(prefix='legacy-publication-e2e-') as tmp:
    spark=(SparkSession.builder.master('local[1]').appName('legacy-publication-e2e')
        .config('spark.sql.catalog.nessie','org.apache.iceberg.spark.SparkCatalog')
        .config('spark.sql.catalog.nessie.type','hadoop').config('spark.sql.catalog.nessie.warehouse',tmp)
        .config('spark.sql.shuffle.partitions','2').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    try:
        spark.conf.unset('spark.sql.catalog.nessie.catalog-impl'); spark.conf.unset('spark.sql.catalog.nessie.io-impl')
        ddl=re.sub(r"LOCATION\s+'s3a://[^']+'",'',Path('/opt/spark/work-dir/jobs/lakehouse/schema.sql').read_text())
        ddl='\n'.join(line for line in ddl.splitlines() if not line.lstrip().startswith('--'))
        for statement in ddl.split(';'):
            if statement.strip():spark.sql(statement)
        for name in core.SILVER+core.GOLD:
            qualified=core.table(name)
            spark.createDataFrame([],spark.table(qualified).schema).writeTo(qualified).append()
        spark.sql('CREATE NAMESPACE IF NOT EXISTS nessie.silver')
        for qualified in WAQI_TABLES:
            spark.sql('CREATE TABLE '+qualified+' (id INT) USING iceberg')
            spark.sql('INSERT INTO '+qualified+' VALUES (1)')
        contract=dict(build_id='b'*64,silver_contract='legacy-v1',
                      expected_scopes=['waqi-silver:full_snapshot'],completed_scopes=['waqi-silver:full_snapshot'])
        bind_build(contract,capture(spark))
        assert core.validate_build_contract(contract,'b'*64)
        verify_build_snapshots(spark,contract)
        inputs={'__build_contract__':contract}
        staged=core.publication(spark,inputs,{}, {},operation='stage:'+'b'*64,activate=False)
        assert core.current(spark) is None
        try:
            core.publication(spark,inputs,{}, {},operation='failure-probe',fail_before_pointer=True)
        except RuntimeError: pass
        else: raise AssertionError('Expected injected publication failure')
        assert core.current(spark) is None
        active=core.publication(spark,inputs,{}, {},operation='activate:'+'b'*64)
        assert core.current(spark)['publication_id']==active['publication_id']
        assert staged['publication_id']!=active['publication_id']
        print('LEGACY_PUBLICATION_END_TO_END_PASSED',flush=True)
    finally:
        spark.stop()
