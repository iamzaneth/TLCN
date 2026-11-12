import pytest
import legacy_ingest
from types import SimpleNamespace
from core import identity
import sys
from unittest.mock import MagicMock


def test_partial_immutable_mirror_uses_fresh_attempt_without_overwrite(monkeypatch):
    seen=[]
    def copy(spark, source, target, sha, size):
        seen.append(target)
        if '/attempt=' not in target:
            raise legacy_ingest.MirrorMismatch('incomplete prior object')
        return target
    monkeypatch.setattr(legacy_ingest, '_copy_verified', copy)
    files=[dict(relative_file='one.csv',uri='s3a://lakehouse/bronze/test',sha256='a'*64,bytes=4)]
    base,rows=legacy_ingest.mirror(None,'waqi/historical','b'*64,files)
    assert len(seen)==2 and '/attempt=' in base and rows[0][4]==base+'/files/one.csv'


def test_mirror_rejects_foreign_source_or_traversal():
    record=dict(relative_file='../outside',uri='s3a://lakehouse/bronze/test',sha256='a'*64,bytes=4)
    with pytest.raises(ValueError,match='relative path'):
        legacy_ingest.mirror(None,'waqi/historical','b'*64,[record])
    record.update(relative_file='one.csv',uri='s3a://other/bronze/test')
    with pytest.raises(ValueError,match='archived'):
        legacy_ingest.mirror(None,'waqi/historical','b'*64,[record])


@pytest.mark.parametrize('uri', [
    's3a://lakehouse/bronze/../../gold/object',
    's3a://lakehouse/bronze/./object',
    's3a://lakehouse/bronze/object?version=other',
    's3a://lakehouse/bronze/object#fragment',
])
def test_mirror_rejects_noncanonical_archive_uri(uri):
    record=dict(relative_file='one.csv',uri=uri,sha256='a'*64,bytes=4)
    with pytest.raises(ValueError):
        legacy_ingest.mirror(None,'waqi/historical','b'*64,[record])


@pytest.mark.parametrize('mutation', ['source', 'dataset_name', 'file_count', 'file_format', 'duplicate', 'none'])
def test_sidecar_replay_requires_complete_identity_and_inventory(mutation):
    files=[dict(relative_file='one.csv',sha256='a'*64,bytes=4)]
    metadata=[('one.csv','csv',4,'a'*64,'s3a://lakehouse/bronze/test/files/one.csv')]
    row=SimpleNamespace(source_file='one.csv',file_format='csv',file_size=4,
                        file_sha256='a'*64,bronze_object=metadata[0][4])
    loaded=[row]
    batch=SimpleNamespace(source='waqi',dataset_name='historical',batch_id='b'*64,file_count=1,
                          input_fingerprint=identity([('one.csv','a'*64,4)]))
    common=SimpleNamespace(metadata_rows=lambda batch:loaded)
    if mutation in ('source','dataset_name'):setattr(batch,mutation,'foreign')
    if mutation=='file_count':batch.file_count=2
    if mutation=='file_format':row.file_format='json'
    if mutation=='duplicate':loaded.append(row)
    if mutation=='none':
        legacy_ingest.validate_loaded_batch(common,batch,'waqi/historical','b'*64,files,metadata)
    else:
        with pytest.raises(legacy_ingest.MirrorMismatch,match='sidecar inventory'):
            legacy_ingest.validate_loaded_batch(common,batch,'waqi/historical','b'*64,files,metadata)


@pytest.mark.parametrize('existing', [
    {'/_file_metadata'},
    {'/_ingestion_manifest'},
    {'/_file_metadata','/_file_metadata/_SUCCESS','/_ingestion_manifest'},
])
def test_incomplete_sidecars_are_retained_without_any_write(monkeypatch, existing):
    # No Spark installation is needed to exercise the failure before writing.
    monkeypatch.setitem(sys.modules,'pyspark.sql',SimpleNamespace(types=SimpleNamespace()))
    base='s3a://lakehouse/bronze/legacy/waqi/historical/batch_id='+'b'*64
    spark=MagicMock()
    class HadoopPath(str):
        def getFileSystem(self, conf):return fs
    fs=SimpleNamespace(exists=lambda path:str(path)[len(base):] in existing)
    spark._jvm.org.apache.hadoop.fs.Path.side_effect=HadoopPath
    files=[dict(relative_file='one.csv',sha256='a'*64,bytes=4)]
    with pytest.raises(legacy_ingest.MirrorMismatch,match='Incomplete'):
        legacy_ingest.ensure_batch(spark,None,base,'waqi/historical','b'*64,files,[])
    spark.createDataFrame.assert_not_called()


def test_ingest_retries_partial_sidecar_into_fresh_retained_mirror(monkeypatch):
    common=MagicMock()
    common.SILVER_TIMEZONE='UTC'
    common.PIPELINE_VERSION='test'
    common.register_dataset.return_value='dataset'
    common.start_run.return_value=SimpleNamespace(skipped=False,run_id='run')
    job=SimpleNamespace(PIPELINE='test',transform=lambda *args:(1,1,0))
    monkeypatch.setitem(sys.modules,'common',common)
    monkeypatch.setitem(sys.modules,'waqi_bronze_to_silver',job)
    calls=[]
    def mirror(spark,dataset,batch,files,force_fresh=False):
        calls.append(force_fresh)
        return ('fresh' if force_fresh else 'stable'),[]
    batches=[]
    def ensure(spark,common,base,*args):
        batches.append(base)
        if base=='stable':raise legacy_ingest.MirrorMismatch('partial sidecars')
        return 'verified batch'
    monkeypatch.setattr(legacy_ingest,'mirror',mirror)
    monkeypatch.setattr(legacy_ingest,'ensure_batch',ensure)
    spark=MagicMock()
    spark.conf.get.return_value='Asia/Ho_Chi_Minh'
    result=legacy_ingest.ingest(spark,'waqi/historical','b'*64,[])
    assert calls==[False,True] and batches==['stable','fresh']
    assert result['bronze_path']=='fresh'
    common.finish_run.assert_called_once()
    assert common.finish_run.call_args.kwargs['status']=='succeeded'
    spark.conf.set.assert_any_call('spark.sql.session.timeZone','Asia/Ho_Chi_Minh')
