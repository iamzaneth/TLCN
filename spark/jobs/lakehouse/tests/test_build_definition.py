"""A retry or activation must not combine different executable definitions."""
import sys
import json
from unittest.mock import Mock, MagicMock

import pytest

from core import bind_build_definition


def test_new_build_pins_definition_and_replays():
    contract = {'completed_scopes': []}
    bind_build_definition(contract, {}, 'a' * 64)
    assert contract['definition_version'] == 'a' * 64
    bind_build_definition(contract, {}, 'a' * 64)
    with pytest.raises(ValueError, match='new build identity'):
        bind_build_definition(contract, {}, 'b' * 64)
    assert contract['definition_version'] == 'a' * 64


@pytest.mark.parametrize('version', [None, 'b' * 64])
def test_completed_scope_cannot_be_adopted_under_different_code(version):
    contract = {'completed_scopes': ['waqi-silver:full_snapshot']}
    inputs = {'waqi-silver:full_snapshot': {'definition_version': version}}
    with pytest.raises(ValueError, match='scope definition'):
        bind_build_definition(contract, inputs, 'a' * 64)
    assert 'definition_version' not in contract


def test_older_build_can_pin_only_when_every_completed_scope_matches():
    contract = {'completed_scopes': ['bronze', 'silver']}
    inputs = {scope: {'definition_version': 'a' * 64} for scope in contract['completed_scopes']}
    bind_build_definition(contract, inputs, 'a' * 64)
    inputs['silver']['definition_version'] = 'b' * 64
    with pytest.raises(ValueError, match='scope definition'):
        bind_build_definition(contract, inputs, 'a' * 64)


def test_legacy_provider_fails_before_opening_spark(monkeypatch):
    import run
    start_spark = Mock(side_effect=AssertionError('must fail before Spark'))
    monkeypatch.setattr(run, 'spark_session', start_spark)
    monkeypatch.setattr(sys, 'argv', ['run.py', '--sources', 'providers', '--legacy-silver',
                                     '--build-id', 'a' * 64])
    with pytest.raises(ValueError, match='one explicit source'):
        run.main()
    start_spark.assert_not_called()


@pytest.mark.parametrize('action', ['--build-id', '--activate-build'])
def test_changed_definition_rejected_before_recovery_or_publication(monkeypatch, action):
    import core
    import run
    spark = MagicMock()
    spark.table.return_value.where.return_value.limit.return_value.collect.return_value = []
    monkeypatch.setattr(run, 'spark_session', lambda: spark)
    monkeypatch.setattr(run, 'bootstrap', lambda spark: None)
    monkeypatch.setattr(core, 'definition_files', lambda: [])
    contract = {'build_id': 'a' * 64, 'definition_version': 'b' * 64,
                'completed_scopes': []}
    monkeypatch.setattr(core, 'staged', lambda *args: {
        'inputs_json': json.dumps({'__build_contract__': contract})})
    recover = Mock(side_effect=AssertionError('must not move working snapshots'))
    publish = Mock(side_effect=AssertionError('must not publish'))
    monkeypatch.setattr(run, 'recover', recover)
    monkeypatch.setattr(run, 'publication', publish)
    monkeypatch.setattr(sys, 'argv', ['run.py', action, 'a' * 64])
    with pytest.raises(ValueError, match='new build identity'):
        run.main()
    recover.assert_not_called()
    publish.assert_not_called()
    spark.stop.assert_called_once()
