"""Fail closed if source bytes, source membership or retained provenance change."""
import json
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import verify_landing_sources as module

@pytest.fixture
def sources(tmp_path,monkeypatch):
    monkeypatch.setattr(module,'ROOT',tmp_path)
    monkeypatch.setattr(module,'REQUIRED',('native/observations',))
    root=tmp_path/'data/landing';source=root/'native/observations/source.csv';source.parent.mkdir(parents=True)
    source.write_text('value\n1\n')
    provenance=tmp_path/'reports/old-manifest.json';provenance.parent.mkdir();provenance.write_text('{"original":true}')
    files=module.inventory(root)
    proof=dict(status='PASS',unresolved_objects=[],bronze_objects=2,classification_counts={'identical':1,'provenance':1},landing_files_sha256=module.hashlib.sha256(module.encoded(files).encode()).hexdigest(),retained_provenance=[dict(path='reports/old-manifest.json',sha256=module.digest(provenance))])
    proof_path=tmp_path/'reports/coverage.json';proof_path.write_text(json.dumps(proof))
    monkeypatch.setattr(module,'provider_inventory',lambda root:dict(runs={'waqi':1,'api_ninjas':1}))
    checkpoint=tmp_path/'reports/checkpoint.json';module.seal(root,checkpoint,proof_path)
    return root,source,provenance,checkpoint,proof_path

def test_landing_only_verifies_without_a_bronze_backup(sources):
    root,source,provenance,checkpoint,_=sources
    result=module.verify_checkpoint(checkpoint)
    assert result['verified'] and result['source_files']==1 and result['bronze_backup_required'] is False
    assert not (root.parent/'source-preservation').exists()
    with pytest.raises(FileExistsError):module.seal(root,checkpoint,sources[-1])

def test_same_size_changed_raw_values_reject_reset(sources):
    _,source,_,checkpoint,_=sources
    source.write_text('value\n2\n')
    with pytest.raises(ValueError,match='changed or is incomplete'):module.verify_checkpoint(checkpoint)

def test_new_unsealed_source_and_missing_source_reject_reset(sources):
    root,source,_,checkpoint,_=sources
    additional=source.with_name('late.csv');additional.write_text('value\n3\n')
    with pytest.raises(ValueError,match='changed or is incomplete'):module.verify_checkpoint(checkpoint)
    additional.unlink();source.unlink()
    with pytest.raises(ValueError,match='no source files'):module.verify_checkpoint(checkpoint)

def test_retained_provenance_is_verified_and_never_silently_discarded(sources):
    _,_,provenance,checkpoint,_=sources
    provenance.write_text('{"original":false}')
    with pytest.raises(ValueError,match='provenance SHA256 mismatch'):module.verify_checkpoint(checkpoint)

def test_source_symlink_and_unresolved_coverage_reject_sealing(sources):
    root,source,_,checkpoint,proof_path=sources
    (source.parent/'escape').symlink_to(proof_path)
    with pytest.raises(ValueError,match='symlink forbidden'):module.inventory(root)
    (source.parent/'escape').unlink()
    proof=json.loads(proof_path.read_text());proof['unresolved_objects']=['unknown-original'];proof_path.write_text(json.dumps(proof))
    with pytest.raises(ValueError,match='Unresolved Bronze'):module.seal(root,checkpoint.with_name('new.json'),proof_path)


def test_cli_provider_replay_defaults_to_landing_and_preserves_explicit_source(tmp_path):
    from lakehouse_ops import provider_replay_args
    checkpoint=tmp_path/'checkpoint.json';checkpoint.write_text(json.dumps(dict(kind='landing_source_checkpoint',providers=dict(root='providers/frozen'))))
    args=['--sources','providers','--start','2026-11-05','--end','2026-11-06']
    result=provider_replay_args(args,checkpoint)
    assert result[-2:]==['--provider-root','/opt/spark/work-dir/landing/providers/frozen'] and args[-1]=='2026-11-06'
    explicit=args+['--provider-root','/explicit/raw'];assert provider_replay_args(explicit,checkpoint)==explicit
    checkpoint.write_text(json.dumps(dict(kind='landing_source_checkpoint',providers=dict(root='../../outside'))))
    with pytest.raises(ValueError):provider_replay_args(args,checkpoint)


def test_static_sources_verify_without_requiring_api_recapture(sources):
    root,_,_,_,proof_path=sources
    checkpoint=proof_path.with_name('static-checkpoint.json')
    module.seal(root,checkpoint,proof_path,retain_provider_history=False)
    result=module.verify_checkpoint(checkpoint)
    assert result['verified'] and result['providers']['status']=='not_retained'
    assert result['providers']['historical_recovery_guaranteed'] is False
    from lakehouse_ops import provider_replay_args
    with pytest.raises(ValueError,match='collect finalized WAQI/Ninjas'):
        provider_replay_args(['--sources','providers'],checkpoint)
    explicit=['--sources','providers','--provider-root','/verified/future-source']
    assert provider_replay_args(explicit,checkpoint)==explicit
    assert provider_replay_args(['--sources','cams'],checkpoint)==['--sources','cams']


def test_static_only_seal_does_not_silently_ignore_new_provider_files(sources):
    root,_,_,_,proof_path=sources
    (root/'providers').mkdir()
    with pytest.raises(ValueError,match='API history must be removed'):
        module.seal(root,proof_path.with_name('static.json'),proof_path,retain_provider_history=False)
