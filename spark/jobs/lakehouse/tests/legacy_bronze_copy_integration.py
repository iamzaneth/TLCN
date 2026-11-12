"""Verify immutable Hadoop copies on a temporary local filesystem."""
import hashlib, tempfile
from pathlib import Path
from pyspark.sql import SparkSession
from legacy_ingest import _copy_verified

with tempfile.TemporaryDirectory(prefix='legacy-bronze-copy-') as tmp:
    root=Path(tmp); source=root/'source'; source.write_bytes(b'legacy bronze fixture')
    target=root/'nested'/'files'/'source'; digest=hashlib.sha256(source.read_bytes()).hexdigest()
    spark=SparkSession.builder.master('local[1]').appName('legacy-bronze-copy').getOrCreate()
    spark.sparkContext.setLogLevel('ERROR')
    try:
        _copy_verified(spark,source.as_uri(),target.as_uri(),digest,source.stat().st_size)
        assert target.read_bytes()==source.read_bytes()
        _copy_verified(spark,source.as_uri(),target.as_uri(),digest,source.stat().st_size)
        target.write_bytes(b'changed')
        try:_copy_verified(spark,source.as_uri(),target.as_uri(),digest,source.stat().st_size)
        except Exception:pass
        else:raise AssertionError('Changed existing mirror must fail')
        print('LEGACY_BRONZE_COPY_INTEGRATION_PASSED',flush=True)
    finally:spark.stop()
