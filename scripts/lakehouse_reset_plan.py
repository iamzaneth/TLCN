#!/usr/bin/env python3
"""Read-only inventory of actual volumes Compose would target; never resets."""
import argparse
import json
from pathlib import Path
import subprocess
from lakehouse_ops import ROOT,compose,resolved

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--compose',type=Path,default=ROOT/'docker-compose.yml')
p.add_argument('--project',default='air-quality-lakehouse')
a=p.parse_args()
if a.project!='air-quality-lakehouse':raise ValueError('Unexpected reset project; this planner is for the canonical local stack')
c=resolved(compose(a.compose,a.project))
# A denied/unreachable daemon is not evidence that all volumes are absent.
subprocess.run(['docker','info','--format','{{.ServerVersion}}'],check=True,
               stdout=subprocess.DEVNULL)
volumes=[]
for key,value in c['volumes'].items():
    if value.get('external'):continue
    result=subprocess.run(['docker','volume','inspect',value['name']],capture_output=True,text=True)
    if result.returncode and 'no such volume' not in result.stderr.lower():
        raise RuntimeError('Volume inspection unavailable; reset blocked: '+value['name'])
    actual=json.loads(result.stdout)[0] if result.returncode==0 else None
    volumes.append(dict(logical_name=key,name=value['name'],exists=actual is not None,
                        host_bind=value.get('driver_opts',{}).get('device'),
                        deletion_effect='volume registration removed; host bind bytes preserved' if value.get('driver_opts') else 'local named-volume bytes lost',
                        inspect=actual))
from verify_landing_sources import verify_checkpoint
landing=verify_checkpoint()
state=subprocess.run(compose(a.compose,a.project)+['exec','-T','postgres','sh','-c','exec psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At'],input="SELECT dag_id||':'||run_id||':'||state FROM dag_run WHERE state IN ('running','queued'); SELECT key FROM variable WHERE key='aq_active_build';",capture_output=True,text=True)
writer_state=state.stdout.splitlines() if state.returncode==0 else ['writer inspection unavailable; reset blocked']
print(json.dumps(dict(project=a.project,dry_run=True,volumes=volumes,
    source_of_truth='Landing',landing_sources=landing,bronze_backup_required=False,
    active_runs_or_leases=writer_state,
    reset_authorized=False,readiness='Source verification passed; review active writers and current acceptance before reset',
    pending=['active writer/DagRun inspection','current acceptance report','unique PostgreSQL/Airflow operational backup']),indent=2))
