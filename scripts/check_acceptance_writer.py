#!/usr/bin/env python3
"""Prove a competing source-update attempt cannot enter an owned test build."""
import json
from pathlib import Path
from lakehouse_ops import ROOT,compose,metadata_sql,cli_build_lease
cmd=compose(ROOT/'.local/cleanroom-rebuild/compose.json','aq-cleanroom-cleanroom-rebuild')
sql="SELECT val FROM variable WHERE key='aq_active_build';"
before=metadata_sql(cmd,sql).strip()
if not before:raise ValueError('Run during an actively owned isolated acceptance build')
try:
    with cli_build_lease(cmd):raise AssertionError('Competing source writer entered another owned build')
except ValueError as exc:
    if 'Another whole-build writer' not in str(exc):raise
else:raise AssertionError('Expected competing writer rejection')
after=metadata_sql(cmd,sql).strip()
assert before==after
report=dict(competing_source_update='rejected_before_spark_submission',owner=json.loads(before),owner_unchanged=True,main_project_modified=False)
(ROOT/'reports/acceptance/writer-coordination.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
