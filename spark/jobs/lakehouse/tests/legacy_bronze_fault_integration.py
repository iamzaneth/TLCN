"""Retained real-S3 copy/partial-sidecar/retry probes in an owned clean room."""
import os
from pathlib import Path
import sys
import tempfile
from uuid import uuid4
from core import identity,spark_session
from bronze import archive,remote_sha256
from legacy_ingest import mirror,ensure_batch,MirrorMismatch,SILVER_DIR,_copy_verified

if not os.environ.get('AQ_LEGACY_ACCEPTANCE_PROJECT','').startswith('aq-legacy-acceptance-'):
    raise ValueError('Real S3 fault probe requires a dedicated legacy acceptance project')
sys.path.insert(0,str(SILVER_DIR))
import common

spark=spark_session(master='local[1]')
try:
    with tempfile.TemporaryDirectory(prefix='legacy-bronze-fault-') as tmp:
        source=Path(tmp)/'fixture.csv';source.write_bytes(b'date,aqi\n2024/2/29,42\n')
        batch=identity('retained-legacy-bronze-fault',uuid4().hex)
        spark._lakehouse_input_files=[]
        archive(spark,source,'acceptance/legacy_faults',batch)
        record=spark._lakehouse_input_files[0]
        files=[dict(relative_file=source.name,uri=record['bronze_uri'],sha256=record['sha256'],bytes=record['bytes'])]
        base,metadata=mirror(spark,'acceptance/legacy_faults',batch,files)
        path=spark._jvm.org.apache.hadoop.fs.Path
        fs=path(base).getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
        partial=path(base+'/_file_metadata/partial')
        output=fs.create(partial,False);output.write(bytearray(b'partial sidecar'));output.close()
        try:ensure_batch(spark,common,base,'acceptance/legacy_faults',batch,files,metadata)
        except MirrorMismatch:pass
        else:raise AssertionError('Partial sidecars accepted')
        assert fs.exists(partial)
        fresh,metadata=mirror(spark,'acceptance/legacy_faults',batch,files,force_fresh=True)
        loaded=ensure_batch(spark,common,fresh,'acceptance/legacy_faults',batch,files,metadata)
        replay=ensure_batch(spark,common,fresh,'acceptance/legacy_faults',batch,files,metadata)
        assert loaded.input_fingerprint==replay.input_fingerprint and loaded.file_count==1
        damaged_batch=identity(batch,'damaged-mirror')
        stable='s3a://lakehouse/bronze/legacy/acceptance/legacy_faults/batch_id='+damaged_batch
        damaged=path(stable+'/files/fixture.csv')
        output=fs.create(damaged,False);output.write(bytearray(b'injected interrupted copy'));output.close()
        damaged_hash=remote_sha256(spark,fs,damaged)
        retried,_=mirror(spark,'acceptance/legacy_faults',damaged_batch,files)
        assert '/attempt=' in retried and remote_sha256(spark,fs,damaged)==damaged_hash
        rejected_target=base+'/files/must-not-exist'
        try:_copy_verified(spark,record['bronze_uri'],rejected_target,'f'*64,record['bytes'])
        except ValueError as exc:assert 'source integrity' in str(exc)
        else:raise AssertionError('Unverified source copied')
        assert not fs.exists(path(rejected_target))
        print('LEGACY_BRONZE_FAULT_INTEGRATION_PASSED '+str(dict(partial_retained=base,
            replay_verified=fresh,corrupt_mirror_retained=stable,retry_verified=retried)),flush=True)
finally:spark.stop()
