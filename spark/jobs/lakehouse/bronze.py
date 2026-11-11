"""Immutable byte archives with remote checksum and size verification."""
from pathlib import Path
from core import checksum,identity,encoded,upsert
BUFFER_BYTES=1024*1024

def remote_sha256(spark, fs, path):
    jvm = spark._jvm
    digest = jvm.java.security.MessageDigest.getInstance("SHA-256")
    source = jvm.java.security.DigestInputStream(fs.open(path), digest)
    sink = jvm.java.io.OutputStream.nullOutputStream()
    jvm.org.apache.hadoop.io.IOUtils.copyBytes(source, sink, BUFFER_BYTES, True)
    return bytes(value & 0xFF for value in digest.digest()).hex()


def archive(spark,path,dataset,batch,metadata=None):
    """Immutable byte copy plus content identity. No writes to original files."""
    path=Path(path);sha=checksum(path);size=path.stat().st_size
    uri='s3a://lakehouse/bronze/'+dataset.lower()+'/'+sha+'/'+path.name
    jpath=spark._jvm.org.apache.hadoop.fs.Path(uri);fs=jpath.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
    if not fs.exists(jpath):
        source=spark._jvm.java.io.FileInputStream(str(path.resolve()))
        sink=fs.create(jpath,False)
        spark._jvm.org.apache.hadoop.io.IOUtils.copyBytes(source,sink,1024*1024,True)
    if remote_sha256(spark,fs,jpath)!=sha:raise ValueError('Bronze checksum mismatch')
    if fs.getFileStatus(jpath).getLen()!=size:raise ValueError('Bronze size mismatch')
    file_id=identity(dataset,sha,path.name)
    record=dict(file_id=file_id,dataset_id=dataset,source_path=str(path),sha256=sha,bytes=size,
        bronze_uri=uri,batch_id=batch,metadata_json=encoded(metadata or {}))
    pending=getattr(spark,'_lakehouse_input_files',None)
    if pending is not None:pending.append(record)
    else:upsert(spark,'input_file',[record])
    return file_id
