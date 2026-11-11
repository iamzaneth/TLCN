"""Immutable Bronze checksum/size failures cannot register trusted input rows."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
import bronze
from core import checksum


@pytest.mark.parametrize('fault',['checksum','size',None])
def test_existing_bronze_bytes_are_independently_verified_before_registration(tmp_path,monkeypatch,fault):
    source=tmp_path/'source.grib';source.write_bytes(b'untouched original source evidence')
    sha=checksum(source);fs=Mock();fs.exists.return_value=True
    fs.getFileStatus.return_value=SimpleNamespace(getLen=lambda:source.stat().st_size+(1 if fault=='size' else 0))
    captured=[]
    def path(uri):captured.append(uri);return SimpleNamespace(getFileSystem=lambda config:fs)
    jvm=SimpleNamespace(org=SimpleNamespace(apache=SimpleNamespace(hadoop=SimpleNamespace(fs=SimpleNamespace(Path=path)))))
    spark=SimpleNamespace(_jvm=jvm,sparkContext=SimpleNamespace(_jsc=SimpleNamespace(hadoopConfiguration=lambda:None)))
    monkeypatch.setattr(bronze,'remote_sha256',lambda *args:'wrong' if fault=='checksum' else sha)
    register=Mock();monkeypatch.setattr(bronze,'upsert',register)
    if fault:
        with pytest.raises(ValueError,match='Bronze .*mismatch'):bronze.archive(spark,source,'CAMS/EAC4','batch')
        register.assert_not_called()
    else:
        file_id=bronze.archive(spark,source,'CAMS/EAC4','batch')
        row=register.call_args.args[2][0]
        assert row['file_id']==file_id and row['sha256']==sha and row['bytes']==source.stat().st_size
    assert captured==['s3a://lakehouse/bronze/cams/eac4/'+sha+'/source.grib']
    fs.create.assert_not_called()
    assert checksum(source)==sha
