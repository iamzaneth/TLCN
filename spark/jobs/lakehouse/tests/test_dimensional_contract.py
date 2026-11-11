"""Cross-component schema and coordinated-activation invariants."""
from pathlib import Path
import re
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import GOLD,KEYS,table,validate_build_contract

@pytest.mark.parametrize('fault',['missing','foreign','null','boolean','string','zero'])
def test_invalid_recovery_inventory_fails_before_any_catalog_access(fault):
    import json
    from core import SILVER,validate_snapshot_pins,recover
    pins={table(n):1 for n in SILVER+GOLD}
    assert validate_snapshot_pins(pins)==pins
    key=next(iter(pins))
    if fault=='missing':pins.pop(key)
    elif fault=='foreign':pins['nessie.unowned.table']=pins.pop(key)
    else:pins[key]={'null':None,'boolean':True,'string':'1','zero':0}[fault]
    with pytest.raises(ValueError):
        recover(object(),{'snapshots_json':json.dumps(pins)})

def test_all_dimensional_products_have_ddl_keys_and_backend_pins():
    from app.repositories.history import GOLD as SERVED
    sql=(Path(__file__).resolve().parents[1]/'schema.sql').read_text()
    declared=set(re.findall(r'CREATE TABLE IF NOT EXISTS nessie.aq_gold\.(\w+)',sql))
    physical={table(n).rsplit('.',1)[1] for n in GOLD}
    assert declared==physical|{'publication','current'}
    assert physical==SERVED
    assert all(KEYS[n] for n in GOLD)
    assert 'fact_pollutant_iaqi' in physical and 'fact_emission' in physical

def test_complete_coordinated_inventory_required_for_activation():
    contract=dict(build_id='b',expected_scopes=['geography:full_snapshot','providers:2026-11-05/2026-11-06:waqi'],completed_scopes=['geography:full_snapshot'])
    with pytest.raises(ValueError,match='incomplete'):validate_build_contract(contract,'b')
    contract['completed_scopes'].append(contract['expected_scopes'][1])
    assert validate_build_contract(contract,'b')
    with pytest.raises(ValueError,match='identity'):validate_build_contract(contract,'other-build')
    contract['completed_scopes'].append('unplanned')
    with pytest.raises(ValueError,match='unplanned'):validate_build_contract(contract,'b')

def test_missing_contract_cannot_activate_even_with_existing_tables():
    with pytest.raises(ValueError):validate_build_contract(None,'b')
