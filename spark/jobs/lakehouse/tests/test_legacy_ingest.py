import pytest
import legacy_ingest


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
