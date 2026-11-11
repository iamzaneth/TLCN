"""Read-only cleanup evidence, including lost test names and archived sources.

Name matching is an inventory aid, not proof of equivalent test assertions.
The test-coverage gate stays incomplete pending semantic review of retirements.
"""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
TEST_ROOTS=('backend/tests','spark/jobs/lakehouse/tests','airflow/tests','scripts/tests')
SOURCE_ROOTS=('backend/app','spark/jobs/lakehouse','airflow/dags','scripts')


def test_names(source):
    return [node.name for node in ast.walk(ast.parse(source))
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith('test_')]


def audit():
    archived=[];problems=[]
    for manifest in sorted((ROOT/'reports/consolidation').glob('retired-*.json')):
        for record in json.loads(manifest.read_text()):
            original=record.get('path',record.get('original'))
            archive=ROOT/record['archive']
            valid=archive.is_file()
            if valid and record.get('sha256'):
                valid=hashlib.sha256(archive.read_bytes()).hexdigest()==record['sha256']
            archived.append(dict(path=original,archive=record['archive'],verified=valid))
            if not valid:problems.append(dict(path=original,problem='missing_or_changed_archive'))
    deleted=subprocess.check_output(['git','diff','--name-only','--diff-filter=D'],cwd=ROOT,text=True).splitlines()
    modules={}
    for path in deleted:
        if path.startswith('backend/') and path.endswith('.py'):
            modules[path[len('backend/'): -3].replace('/','.')]=path
        if path.startswith('spark/jobs/') and path.endswith('.py'):
            modules[path[len('spark/jobs/'): -3].replace('/','.')]=path
    incoming=[]
    for root in SOURCE_ROOTS:
        for path in (ROOT/root).rglob('*.py'):
            for node in ast.walk(ast.parse(path.read_text())):
                imports=([n.name for n in node.names] if isinstance(node,ast.Import) else
                         [node.module] if isinstance(node,ast.ImportFrom) and node.module else [])
                for name in imports:
                    if name in modules:
                        incoming.append(dict(consumer=str(path.relative_to(ROOT)),line=node.lineno,
                                             deleted_module=modules[name]))
    active={}
    for root in TEST_ROOTS:
        for path in (ROOT/root).glob('test*.py'):
            for name in test_names(path.read_text()):active.setdefault(name,[]).append(str(path.relative_to(ROOT)))
    retired=[]
    changed=subprocess.check_output(['git','diff','--name-only','--diff-filter=MD'],cwd=ROOT,text=True).splitlines()
    for path in changed:
        if not Path(path).name.startswith('test') or not path.endswith('.py'):continue
        archive=ROOT/'docs/audit/pre-consolidation/source'/(path+'.txt')
        source=archive.read_text() if archive.is_file() else subprocess.check_output(['git','show','HEAD:'+path],cwd=ROOT,text=True)
        same_file=set(test_names((ROOT/path).read_text())) if (ROOT/path).is_file() else set()
        missing=[name for name in test_names(source) if name not in same_file]
        if not missing and path not in deleted:continue
        retired.append(dict(path=path,archive=str(archive.relative_to(ROOT)) if archive.is_file() else 'Git HEAD',
            tests=[dict(name=n,matching_active_names=active.get(n,[]),
                        status='NAME_MATCH_REVIEW_ASSERTIONS' if n in active else 'REQUIRES_SEMANTIC_REVIEW') for n in missing]))
    return dict(archive_entries=len(archived),archive_problems=problems,deleted_import_references=incoming,
        retired_files=len(retired),retired_test_functions=sum(len(r['tests']) for r in retired),
        preserved_by_name=sum(bool(t['matching_active_names']) for r in retired for t in r['tests']),
        test_coverage_gate='INCOMPLETE',files=retired)


if __name__=='__main__':
    result=audit()
    output=ROOT/'reports/consolidation/recovery/test-retirement-inventory.json'
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='files'}))
    raise SystemExit(bool(result['archive_problems'] or result['deleted_import_references']))
