"""Assertion-level retirement inventory. Unproven equivalence stays unresolved."""
import ast
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from audit_consolidation import audit


def functions(text):
    tree=ast.parse(text)
    return [n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_')]


def assertions(node):
    found=[]
    for n in ast.walk(node):
        if isinstance(n,ast.Assert):found.append(ast.unparse(n))
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and (n.func.attr.startswith('assert') or n.func.attr in ('raises','subTest')):
            found.append(ast.unparse(n))
    return found


def main():
    inventory=json.loads((ROOT/'reports/consolidation/recovery/test-retirement-inventory.json').read_text())
    active={}
    for root in ('backend/tests','spark/jobs/lakehouse/tests','airflow/tests','scripts/tests'):
        for p in (ROOT/root).glob('test_*.py'):
            for node in functions(p.read_text()):
                active.setdefault(node.name,[]).append(dict(path=str(p.relative_to(ROOT)),line=node.lineno,assertions=assertions(node)))
    records=[]
    for entry in inventory['files']:
        archive=ROOT/entry['archive'] if entry.get('archive') else None
        if archive and archive.exists():text=archive.read_text()
        else:
            import subprocess
            text=subprocess.check_output(['git','show','HEAD:'+entry['path']],cwd=ROOT,text=True)
        nodes={node.name:node for node in functions(text)}
        for test in entry['tests']:
            node=nodes[test['name']];old=assertions(node);candidates=active.get(node.name,[])
            identical=[candidate for candidate in candidates if candidate['assertions']==old and old]
            records.append(dict(original=entry['path'],test=node.name,old_assertions=old,
                old_body=ast.unparse(node),canonical_candidates=candidates,
                status='IDENTICAL_ASSERTIONS_REQUIRES_FIXTURE_REVIEW' if identical else 'REQUIRES_SEMANTIC_REVIEW',
                resolution='No equivalence claimed from names or assertion text alone; fixtures and scientific contracts require review'))
    reviewed={
      ('spark/jobs/gold/tests/test_schema_compatibility.py','test_type_change_and_missing_columns_still_fail'):
        ('REPLACED_CANONICAL_ASSERTIONS','spark/jobs/lakehouse/tests/test_bootstrap_contract.py','Canonical bootstrap rejects missing/type/nullability drift before data writes; expected/actual diagnostics replace the former comparison helper dictionary.'),
      ('spark/jobs/gold/tests/test_schema_compatibility.py','test_extra_columns_are_not_silently_ignored'):
        ('REPLACED_CANONICAL_ASSERTIONS','spark/jobs/lakehouse/tests/test_bootstrap_contract.py','Extra columns cause strict bootstrap rejection, verified before recovery/data mutation.'),
      ('spark/jobs/gold/tests/test_schema_compatibility.py','test_append_migration_order_is_safe_for_named_writes'):
        ('INTENTIONALLY_RETIRED_POLICY','spark/jobs/lakehouse/core.py:bootstrap','Automatic additive/order compatibility is unsupported in strict canonical bootstrap. Existing incompatible physical schemas fail closed; no destructive repair or automatic migration.'),
      ('backend/tests/test_dashboard_aqi_averages.py','test_mean_preserves_zero_missing_and_fraction'):
        ('REPLACED_CANONICAL_ASSERTIONS','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py:test_period_year_isolation_preserves_zero_null_fraction_and_daily_counts','Removed reader-side mean helper; canonical persisted daily-period sufficient statistics now assert zero + 101 + NULL gives 50.5 with two eligible days, and empty year stays NULL.'),
      ('backend/tests/test_dashboard_aqi_averages.py','test_yearly_equal_month_weights_and_year_isolation'):
        ('REPLACED_CORRECTED_SCIENTIFIC_POLICY','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py','Equal-month weighting is scientifically obsolete. Unequal-month test requires annual=100/32 from daily sufficient statistics; separate year-isolation test retains NULL year, zero, fraction and day-count assertions.')
    }
    for record in records:
        resolution=reviewed.get((record['original'],record['test']))
        if resolution:record.update(status=resolution[0],canonical_replacement=resolution[1],resolution=resolution[2])
    result=dict(gate='INCOMPLETE',semantically_reviewed=len(reviewed),retired_functions=len(records),records=records,
                current_suite='See python-with-live.xml; passing current tests does not close retirement gaps')
    (ROOT/'reports/clean-rebuild/test-coverage-reconciliation.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(retired_functions=len(records),gate='INCOMPLETE')))

if __name__=='__main__':main()
