"""Raw finalized provider contracts, including partial component-only failures."""
from datetime import timedelta
import json
import pytest
import provider
from provider_equivalence_integration import fixture,DAY
from core import HERE


@pytest.mark.parametrize('aqi',[-1,1.5,float('nan'),float('inf')])
def test_invalid_overall_aqi_is_rejected_from_verified_raw_manifest(tmp_path,monkeypatch,aqi):
    fixture(tmp_path,[{'aqi':aqi}])
    monkeypatch.setattr(provider,'rows',lambda spark,name:[])
    monkeypatch.setattr(provider,'bronze',lambda *args,**kwargs:'raw-evidence')
    policy=json.loads((HERE/'policies.json').read_text())
    with pytest.raises(ValueError):provider.ingest(object(),tmp_path,'batch',DAY,DAY+timedelta(days=1),policy,'waqi')


def test_partial_failed_non_json_attempt_is_preserved_without_parsing_or_withdrawal(tmp_path,monkeypatch):
    fixture(tmp_path,[{}]);base=tmp_path/'provider-manifests';inventory=json.loads((base/'inventory.json').read_text())
    run=inventory['runs'][0];path=base/run['manifest_relative_path'];manifest=json.loads(path.read_text());record=manifest['records'][0]
    raw=base/record['raw_object_path'];raw.write_bytes(b'HTTP 500 upstream unavailable')
    from core import checksum
    record.update(outcome='failed',validation_status='invalid',payload_sha256=checksum(raw))
    manifest.update(status='partial',successful_records=0,failed_records=1);path.write_text(json.dumps(manifest))
    run.update(status='partial',successful_records=0,failed_records=1,manifest_sha256=checksum(path))
    from provider_manifest import verified_manifest
    verified=dict(run,manifest_object_path=run['manifest_relative_path'])
    objects=verified_manifest(verified,'waqi','','',landing_root=base/'waqi')
    assert len(objects)==2 and objects[1][1]==b'HTTP 500 upstream unavailable'
    # A failed raw response is retained as raw evidence, never a reading or an
    # implicit withdrawal of previously accepted history.
    assert record['outcome']=='failed' and record['validation_status']=='invalid'


def test_component_failure_does_not_withdraw_valid_native_overall_aqi():
    from provider import overall_quality
    partial=dict(validation_status='partial',validation_errors={'pm25':'provider_invalid'})
    assert overall_quality(partial,42.)=='ok'
    assert overall_quality(partial,0.)=='ok'
    assert overall_quality(dict(partial,validation_errors={'overall_aqi':'provider_invalid'}),42.)=='missing'
    assert overall_quality(partial,None)=='missing'


@pytest.mark.parametrize('field', ['pm25_aqi','pm25_concentration'])
def test_ninjas_field_errors_preserve_the_other_measurement(tmp_path,monkeypatch,field):
    from provider_equivalence_integration import fixture
    from core import checksum
    fixture(tmp_path,[{}],'api_ninjas')
    base=tmp_path/'provider-manifests';inventory=json.loads((base/'inventory.json').read_text())
    run=inventory['runs'][0];path=base/run['manifest_relative_path']
    manifest=json.loads(path.read_text());record=manifest['records'][0]
    record.update(outcome='partial',validation_status='partial',validation_errors={field:'provider_invalid'})
    path.write_text(json.dumps(manifest));run['manifest_sha256']=checksum(path)
    (base/'inventory.json').write_text(json.dumps(inventory))
    monkeypatch.setattr(provider,'rows',lambda *args:[])
    monkeypatch.setattr(provider,'bronze',lambda *args,**kwargs:'evidence')
    policy=json.loads((HERE/'policies.json').read_text())
    prepared=provider.prepare(object(),tmp_path,'batch',DAY,DAY+timedelta(days=1),policy,'api_ninjas')
    parts={row['metric']:row for row in prepared['component_obs']}
    assert (parts['iaqi_pm25']['value'] is None)==(field=='pm25_aqi')
    assert (parts['concentration_pm25']['native_value'] is None)==(field=='pm25_concentration')


def test_location_mapping_changes_cannot_leak_stale_historical_filters():
    from provider import validate_location_dependency
    old=dict(latitude=21.,longitude=105.,province_id='01',mapping_status='verified',name='old label')
    validate_location_dependency(old,dict(old,name='new label'))
    validate_location_dependency(None,old)
    for change in (dict(latitude=22.),dict(province_id='02'),dict(mapping_status='unverified')):
        with pytest.raises(ValueError,match='dependent location migration'):validate_location_dependency(old,dict(old,**change))
