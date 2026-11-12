from types import SimpleNamespace
from unittest.mock import Mock
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import legacy_acceptance_image as images


def test_alias_is_created_for_exact_pinned_image_without_pulling(monkeypatch):
    identifier='sha256:'+'a'*64
    monkeypatch.setattr(images.subprocess,'check_output',lambda *args,**kwargs:identifier+'\n')
    run=Mock(side_effect=[SimpleNamespace(returncode=1),SimpleNamespace(returncode=0)])
    monkeypatch.setattr(images.subprocess,'run',run)
    alias,pinned=images.task_image_alias(identifier)
    assert pinned==identifier and alias=='aq-legacy-spark:'+'a'*64
    assert run.call_args.args[0]==['docker','image','tag',identifier,alias]


def test_existing_alias_cannot_be_retargeted_silently(monkeypatch):
    monkeypatch.setattr(images.subprocess,'check_output',lambda *args,**kwargs:'sha256:'+'a'*64)
    run=Mock(return_value=SimpleNamespace(returncode=0,stdout='sha256:'+'b'*64))
    monkeypatch.setattr(images.subprocess,'run',run)
    with pytest.raises(ValueError,match='refusing overwrite'):images.task_image_alias('source')
    assert run.call_count==1
