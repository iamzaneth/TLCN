"""Verify a small immutable mirror in an acceptance-only MinIO prefix.

Creates retained objects under bronze/acceptance and bronze/legacy/acceptance;
no Iceberg tables, publication pointers, or production source objects change.
"""
import tempfile
import sys
from pathlib import Path
from uuid import uuid4
from core import identity, spark_session
from bronze import archive
from legacy_ingest import mirror, ensure_batch, SILVER_DIR
sys.path.insert(0,str(SILVER_DIR))
import common

with tempfile.TemporaryDirectory(prefix='legacy-minio-check-') as tmp:
    path=Path(tmp)/'fixture.csv'; path.write_bytes(b'date,aqi\n2025/1/1,5\n')
    batch=identity('legacy-mirror-acceptance',uuid4().hex)
    spark=spark_session(master='local[1]')
    try:
        spark._lakehouse_input_files=[]
        archive(spark,path,'acceptance/legacy_copy',batch)
        record=spark._lakehouse_input_files[0]
        entries=[dict(relative_file='fixture.csv',uri=record['bronze_uri'],sha256=record['sha256'],bytes=record['bytes'])]
        base,rows=mirror(spark,'acceptance/legacy_copy',batch,entries)
        again,rows_again=mirror(spark,'acceptance/legacy_copy',batch,entries)
        assert base==again and rows==rows_again and rows[0][4]==base+'/files/fixture.csv'
        loaded=ensure_batch(spark,common,base,'acceptance/legacy_copy',batch,entries,rows)
        replay=ensure_batch(spark,common,base,'acceptance/legacy_copy',batch,entries,rows)
        assert loaded.input_fingerprint==replay.input_fingerprint and loaded.file_count==1
        print('LEGACY_BRONZE_MINIO_INTEGRATION_PASSED',flush=True)
    finally:spark.stop()
