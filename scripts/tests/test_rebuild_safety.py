"""Operational safety regressions independent of Docker state."""
import importlib.util
from pathlib import Path
import sys
import pytest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from preserve_bronze import object_path
from lakehouse_ops import check_config


def test_backup_path_traversal_rejected(tmp_path):
    with pytest.raises(ValueError):object_path(tmp_path,'../../outside')
    assert object_path(tmp_path,'source/a file.csv').is_relative_to(tmp_path/'bronze')


def test_wrong_project_fails_before_any_command():
    with pytest.raises(ValueError,match='project identity'):check_config({'name':'original'},'cleanroom')


def test_bootstrap_credentials_required_without_exposing_values():
    cfg={'name':'p','services':{'postgres':{'environment':{}},'minio':{'environment':{}},'airflow-init':{'environment':{}}}}
    with pytest.raises(ValueError,match='POSTGRES_PASSWORD'):check_config(cfg,'p')


def test_preservation_verify_does_not_rewrite_a_protected_manifest(tmp_path,monkeypatch):
    import argparse,hashlib,json
    import preserve_bronze as module
    destination=tmp_path/'protected';(destination/'bronze').mkdir(parents=True)
    (destination/'bronze/source.csv').write_bytes(b'original')
    manifest=destination/'sha256-manifest.verified.json';manifest.write_bytes(b'protected immutable manifest bytes')
    before=manifest.read_bytes();digest=hashlib.sha256(b'original').hexdigest()
    monkeypatch.setattr(module,'resolved',lambda cmd:{})
    monkeypatch.setattr(module,'inventory',lambda cfg:[{'key':'source.csv','size':8,'etag':'stable'}])
    monkeypatch.setattr(module,'remote_command',lambda cfg,script:'0 '+digest+'  -\n')
    args=argparse.Namespace(compose=tmp_path/'compose.json',project='isolated',verify=True,copy=False,destination=destination,output=tmp_path/'verification.json')
    module.run(args)
    assert manifest.read_bytes()==before
    assert json.loads(args.output.read_text())['verified'] is True
