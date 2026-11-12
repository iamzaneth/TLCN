"""Every registered publication protects its complete pin inventory."""
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from core import SILVER,GOLD,table
from retention import inventory


def registry():
    pins={table(n):1 for n in SILVER+GOLD}
    records=[dict(publication_id='current',snapshots_json=json.dumps(pins)),
             dict(publication_id='failed-stage',snapshots_json=json.dumps({k:2 for k in pins}))]
    head=dict(records[0],channel='history')
    return records,head


class Catalog:
    def __init__(self,missing=False):self.missing=missing
    def table(self,name):
        assert name.endswith('.snapshots')
        available=[SimpleNamespace(snapshot_id=1)]
        if not self.missing:available.append(SimpleNamespace(snapshot_id=2))
        return SimpleNamespace(select=lambda column:SimpleNamespace(collect=lambda:available))


def inspect(records,head,missing=False):
    with patch('retention.rows',return_value=records),patch('retention.current',return_value=head):
        return inventory(Catalog(missing))


def test_current_and_failed_stage_snapshots_are_both_protected():
    records,head=registry();result=inspect(records,head)
    assert result['cleanup_enabled'] is False and result['delete_candidates']==[]
    assert result['missing_references']==[]
    assert len(result['referenced_snapshots'])==28
    assert all(refs=={'1':['current'],'2':['failed-stage']} for refs in result['referenced_snapshots'].values())


def test_missing_retained_snapshots_are_reported_without_deletion():
    records,head=registry();result=inspect(records,head,missing=True)
    assert len(result['missing_references'])==28
    assert {r['snapshot_id'] for r in result['missing_references']}=={'2'}
    assert result['delete_candidates']==[]


def test_unregistered_current_and_mismatched_registry_are_rejected():
    records,head=registry()
    for invalid in (dict(head,publication_id='unknown'),dict(head,snapshots_json='{}')):
        with pytest.raises(ValueError):inspect(records,invalid)


def test_partial_or_foreign_retained_inventory_fails_closed():
    records,head=registry()
    for pins in ({},{'nessie.foreign.fact':1}):
        damaged=records+[dict(publication_id='damaged',snapshots_json=json.dumps(pins))]
        with pytest.raises(ValueError):inspect(damaged,head)


def test_legacy_and_provider_input_snapshots_are_retained_with_publications():
    from core import identity
    from legacy_snapshots import WAQI_TABLES,PROVIDER_TABLES
    def manifest(tables):
        pins={name:2 for name in tables}
        return dict(version=1,snapshots=pins,fingerprint=identity('legacy-silver-snapshots-v1',pins))
    records,head=registry()
    records[0]['inputs_json']=json.dumps({'__build_contract__':dict(
        legacy_waqi_snapshots=manifest(WAQI_TABLES),
        legacy_provider_snapshots={'scope':{'manifest':manifest(PROVIDER_TABLES)}})})
    result=inspect(records,head)
    for qualified in WAQI_TABLES|PROVIDER_TABLES:
        assert result['referenced_snapshots'][qualified]=={'2':['current']}
    missing=inspect(records,head,missing=True)['missing_references']
    assert WAQI_TABLES|PROVIDER_TABLES <= {entry['table'] for entry in missing}
