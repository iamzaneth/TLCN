from pathlib import Path
from types import SimpleNamespace
import copy
import hashlib
import shutil
import sys
import types
import pytest
import static_staging


def test_static_bronze_roundtrip_and_checksum_failure(tmp_path,monkeypatch):
    root=tmp_path/'landing';src=root/'waqi/historical/a.csv';src.parent.mkdir(parents=True);src.write_text('date,aqi\n2003-01-01,20\n')
    objects=tmp_path/'objects';objects.mkdir();remote={}
    spark=SimpleNamespace(_lakehouse_input_files=[])
    def archive(spark,path,dataset,batch,metadata):
        sha=hashlib.sha256(path.read_bytes()).hexdigest();uri='s3a://lakehouse/bronze/'+dataset+'/'+sha+'/'+path.name
        target=objects/sha;shutil.copyfile(path,target);remote[uri]=target
        record=dict(file_id=sha,dataset_id=dataset,bronze_uri=uri,sha256=sha,bytes=path.stat().st_size)
        spark._lakehouse_input_files.append(record);return sha
    monkeypatch.setitem(sys.modules,'bronze',SimpleNamespace(archive=archive))
    sources=types.ModuleType('sources');sources.bronze=lambda *args:None
    monkeypatch.setitem(sys.modules,'sources',sources)
    class JPath(str):
        def getFileSystem(self,config):return self
        def copyToLocalFile(self,delete,source,target,raw):shutil.copyfile(remote[str(source)],str(target))
    spark._jvm=SimpleNamespace(org=SimpleNamespace(apache=SimpleNamespace(hadoop=SimpleNamespace(fs=SimpleNamespace(Path=JPath)))))
    spark.sparkContext=SimpleNamespace(_jsc=SimpleNamespace(hadoopConfiguration=lambda:None))
    records=static_staging.archive_sources(spark,root,'waqi/historical',[src],'batch')
    hashes={'waqi/historical/a.csv':hashlib.sha256(src.read_bytes()).hexdigest()}
    with static_staging.restored_sources(spark,records,hashes) as frozen:
        target=frozen/'waqi/historical/a.csv'
        assert target.read_bytes()==src.read_bytes()
        assert sources.bronze(spark,target,'waqi/historical','batch')==records[0]['record']['file_id']
    remote[records[0]['record']['bronze_uri']].write_text('corrupted')
    with pytest.raises(ValueError,match='checksum'):
        with static_staging.restored_sources(spark,records,hashes):pass
