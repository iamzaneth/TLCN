"""Source-backed ingestion assertions recovered from retired wide-cube tests."""
import copy,json,os
from pathlib import Path
from datetime import date
import pytest
import cams
from physics import CONTRACTS
from core import checksum
from identities import DataQualityError


def fixture_files(tmp_path):
    import eccodes as ec
    original=Path(os.environ.get('AQ_CAMS_GRIB_ROOT',str(Path(__file__).resolve().parents[4]/'data/landing/CAMS/EAC4')))
    folder=tmp_path/'CAMS/EAC4';folder.mkdir(parents=True)
    for name in CONTRACTS:
        source=original/name/'2003.grib'
        assert source.is_file(),'Required real-source fixture missing: '+str(source)
        target=folder/name/'2003.grib';target.parent.mkdir()
        with source.open('rb') as stream,target.open('wb') as out:
            for _ in range(2):
                handle=ec.codes_grib_new_from_file(stream)
                assert handle is not None
                try:out.write(ec.codes_get_message(handle))
                finally:ec.codes_release(handle)
    return folder


def ingest(monkeypatch,root):
    outputs={};archives=[]
    def archive(spark,path,dataset,batch,metadata):
        archives.append(dict(sha256=checksum(path),bytes=path.stat().st_size,metadata=metadata))
        return 'source-'+path.name
    monkeypatch.setattr(cams,'bronze',archive)
    monkeypatch.setattr(cams,'upsert',lambda spark,name,rows:outputs.setdefault(name,[]).extend(copy.deepcopy(rows)))
    result=cams.ingest(object(),root,'frozen-test-batch',date(2003,1,1),date(2003,1,2))
    return result,outputs,archives


def test_all_twenty_native_streams_align_and_replay_without_source_mutation(tmp_path,monkeypatch):
    folder=fixture_files(tmp_path);before={p.relative_to(folder).as_posix():checksum(p) for p in folder.rglob('*.grib')}
    first,outputs,archives=ingest(monkeypatch,tmp_path)
    assert first['cube_times']==2 and len(outputs['cams_cube'])==40 and len(outputs['cams_grid'])==1
    assert {r['metric'] for r in outputs['cams_cube']}==set(CONTRACTS)
    assert len({(r['grid_id'],r['valid_time_utc'],r['metric']) for r in outputs['cams_cube']})==40
    assert all(r['source_file_id']=='source-'+r['metric']+'.grib' for r in outputs['cams_cube'])
    assert len(archives)==20 and all(a['bytes']>0 and a['metadata']['kind']=='unaltered_grib_messages' for a in archives)
    second,replayed,repeated_archives=ingest(monkeypatch,tmp_path)
    assert first==second and outputs==replayed and archives==repeated_archives
    assert before=={p.relative_to(folder).as_posix():checksum(p) for p in folder.rglob('*.grib')}


def test_missing_twenty_field_inventory_fails_closed(tmp_path,monkeypatch):
    folder=fixture_files(tmp_path)
    # Move only this temporary test fixture; original archives remain read-only.
    (folder/'q_model/2003.grib').rename(tmp_path/'omitted-q.grib')
    with pytest.raises(ValueError,match='20 physical fields'):ingest(monkeypatch,tmp_path)


@pytest.mark.parametrize('field,key,value',[('co','units','ug/m3'),('co','level',59),('co','shortName','tcco')])
def test_invalid_native_contract_never_reaches_a_standardized_cube(tmp_path,monkeypatch,field,key,value):
    import eccodes as ec
    folder=fixture_files(tmp_path);path=folder/field/'2003.grib';changed=[]
    with path.open('rb') as stream:
        while True:
            h=ec.codes_grib_new_from_file(stream)
            if h is None:break
            try:
                # GRIB units are a derived read-only key. For that case use the
                # exact native metadata contract check on decoded messages.
                if key=='units':
                    from grib import measurement_contract
                    with pytest.raises(DataQualityError):measurement_contract(dict(paramId=210123,shortName='co',units=value))
                    return
                ec.codes_set(h,key,value);changed.append(ec.codes_get_message(h))
            finally:ec.codes_release(h)
    path.write_bytes(b''.join(changed))
    with pytest.raises((ValueError,RuntimeError)):ingest(monkeypatch,tmp_path)


def test_identical_duplicate_native_message_is_rejected_without_scalar_writes(tmp_path,monkeypatch):
    import eccodes as ec
    folder=fixture_files(tmp_path);path=folder/'pm2p5/2003.grib'
    with path.open('rb') as stream:
        h=ec.codes_grib_new_from_file(stream)
        try:duplicate=ec.codes_get_message(h)
        finally:ec.codes_release(h)
    with path.open('ab') as stream:stream.write(duplicate)
    outputs={}
    monkeypatch.setattr(cams,'bronze',lambda *args,**kwargs:'raw-evidence')
    monkeypatch.setattr(cams,'upsert',lambda spark,name,rows:outputs.setdefault(name,[]).extend(rows))
    with pytest.raises(ValueError,match='field times differ'):cams.ingest(object(),tmp_path,'batch',date(2003,1,1),date(2003,1,2))
    assert not outputs
