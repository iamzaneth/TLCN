import copy
from unittest.mock import MagicMock
import pytest
import core
from legacy_snapshots import WAQI_TABLES, capture, read, validate_manifest


def test_manifest_pins_all_inputs_and_read_uses_pinned_id(monkeypatch):
    pins = {name: i + 1 for i, name in enumerate(sorted(WAQI_TABLES))}
    monkeypatch.setattr(core, 'snapshot', lambda spark, name: pins[name])
    spark = MagicMock()
    manifest = capture(spark)
    assert manifest['snapshots'] == pins
    table = sorted(WAQI_TABLES)[0]
    read(spark, manifest, table)
    spark.read.option.assert_called_once_with('snapshot-id', str(pins[table]))
    spark.read.option.return_value.table.assert_called_once_with(table)


def test_missing_or_modified_pin_fails_closed(monkeypatch):
    monkeypatch.setattr(core, 'snapshot', lambda spark, name: 123)
    manifest = capture(MagicMock())
    missing = copy.deepcopy(manifest)
    missing['snapshots'].pop(next(iter(WAQI_TABLES)))
    with pytest.raises(ValueError, match='inventory'):
        validate_manifest(missing)
    modified = copy.deepcopy(manifest)
    modified['snapshots'][next(iter(WAQI_TABLES))] = 456
    with pytest.raises(ValueError, match='fingerprint'):
        validate_manifest(modified)
    with pytest.raises(ValueError, match='not pinned'):
        read(MagicMock(), manifest, 'nessie.silver.unrelated')


def test_capture_rejects_empty_snapshot(monkeypatch):
    monkeypatch.setattr(core, 'snapshot', lambda spark, name: None)
    with pytest.raises(ValueError, match='snapshot ID'):
        capture(MagicMock())


def test_build_contract_binds_manifest_and_rejects_changed_snapshot(monkeypatch):
    from legacy_snapshots import bind_build
    monkeypatch.setattr(core, 'snapshot', lambda spark, name: 123)
    manifest = capture(MagicMock())
    contract = dict(build_id='build', expected_scopes=['waqi'], completed_scopes=['waqi'])
    bind_build(contract, manifest)
    assert core.validate_build_contract(contract, 'build')
    manifest['snapshots'][next(iter(WAQI_TABLES))] = 456
    assert core.validate_build_contract(contract, 'build')
    contract['legacy_waqi_snapshots']['snapshots'][next(iter(WAQI_TABLES))] = 456
    with pytest.raises(ValueError, match='fingerprint'):
        core.validate_build_contract(contract, 'build')
    other = capture(MagicMock())
    with pytest.raises(ValueError, match='changed'):
        bind_build(contract, other)


def test_activation_verifies_all_bound_snapshot_reads(monkeypatch):
    from legacy_snapshots import bind_build, verify_build_snapshots
    monkeypatch.setattr(core, 'snapshot', lambda spark, name: 123)
    spark = MagicMock()
    contract = {'build_id': 'build'}
    bind_build(contract, capture(spark))
    verify_build_snapshots(spark, contract)
    assert spark.read.option.return_value.table.call_count == len(WAQI_TABLES)
    spark.read.option.return_value.table.return_value.limit.return_value.collect.side_effect = RuntimeError('expired snapshot')
    with pytest.raises(RuntimeError, match='expired'):
        verify_build_snapshots(spark, contract)


def test_legacy_build_requires_snapshot_for_each_silver_scope():
    contract = dict(build_id='b', silver_contract='legacy-v1',
        expected_scopes=['waqi-silver:full_snapshot'], completed_scopes=['waqi-silver:full_snapshot'])
    with pytest.raises(ValueError, match='snapshot missing'):
        core.validate_build_contract(contract, 'b')
