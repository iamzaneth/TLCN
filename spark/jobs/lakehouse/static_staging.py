"""Archive and restore immutable static Landing sources for staged builds."""
from contextlib import contextmanager
from pathlib import Path
import tempfile
from core import checksum


def archive_sources(spark, root, dataset, paths, batch):
    from bronze import archive
    root=Path(root).resolve(); records=[]
    for path in paths:
        path=Path(path).resolve(); relative=path.relative_to(root).as_posix()
        file_id=archive(spark,path,dataset,batch,{'original_relative_path':relative,'kind':'original_landing_file'})
        record=next(r for r in reversed(spark._lakehouse_input_files) if r['file_id']==file_id)
        records.append(dict(relative_path=relative,record=record))
    return records


@contextmanager
def restored_sources(spark, records, expected_hashes):
    import sources
    if not records or {r['relative_path']:r['record']['sha256'] for r in records}!=expected_hashes:
        raise ValueError('Static Bronze inventory differs from source inventory')
    with tempfile.TemporaryDirectory(prefix='aq-static-bronze-') as tmp:
        root=Path(tmp);by_path={}
        for item in records:
            relative=Path(item['relative_path']);record=item['record']
            if relative.is_absolute() or '..' in relative.parts or not record['bronze_uri'].startswith('s3a://lakehouse/bronze/'):
                raise ValueError('Invalid static Bronze inventory path')
            target=root/relative;target.parent.mkdir(parents=True,exist_ok=True)
            remote=spark._jvm.org.apache.hadoop.fs.Path(record['bronze_uri'])
            fs=remote.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
            fs.copyToLocalFile(False,remote,spark._jvm.org.apache.hadoop.fs.Path(str(target)),True)
            if target.stat().st_size!=record['bytes'] or checksum(target)!=record['sha256']:
                raise ValueError('Static Bronze checksum mismatch')
            by_path[str(target.resolve())]=record
        previous=sources.bronze
        def reuse(spark,path,dataset,batch,metadata=None):
            record=by_path.get(str(Path(path).resolve()))
            if record is None or record['dataset_id']!=dataset:
                raise ValueError('Static Silver requested an unverified Bronze file')
            spark._lakehouse_input_files.append(record)
            return record['file_id']
        sources.bronze=reuse
        try:yield root
        finally:sources.bronze=previous
