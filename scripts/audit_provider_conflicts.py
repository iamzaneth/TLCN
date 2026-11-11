"""Read-only raw-clock conflict evidence; never selects an ambiguous revision."""
import argparse,json,sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'spark/jobs/lakehouse'))
from core import checksum,identity
from sources import instant,number,VN
from analytics import selected_provider
from datetime import date
p=argparse.ArgumentParser();p.add_argument('root',type=Path);args=p.parse_args()
base=args.root/'provider-manifests';inventory=json.loads((base/'inventory.json').read_text());groups=defaultdict(list)
for run in inventory['runs']:
    if run['source']!='waqi':continue
    manifest=base/run['manifest_relative_path'];assert checksum(manifest)==run['manifest_sha256']
    for r in json.loads(manifest.read_text())['records']:
        if r.get('outcome') not in ('valid','partial'):continue
        raw=base/r['raw_object_path'];assert checksum(raw)==r['payload_sha256']
        data=json.loads(raw.read_text())['data'];key=str(r['requested_source_uid']);at=instant(data['time']['iso']).isoformat()
        groups[key,at].append(dict(value=number(data.get('aqi')),qc='ok' if r['validation_status']=='valid' else 'missing',run_id=run['run_id'],revision_id=identity(run['run_id'],key,r['payload_sha256']),payload_sha256=r['payload_sha256'],supersedes_revision_id=r.get('supersedes_revision_id'),collected_at_utc=r['collected_at_utc'],scheduled_at_utc=run['scheduled_hour_utc'],raw_object_path=r['raw_object_path']))
conflicts=[dict(station=k[0],actual_observation_utc=k[1],readings=v) for k,v in groups.items() if len({(r['value'],r['qc']) for r in v})>1]
for conflict in conflicts:
    actual=instant(conflict['actual_observation_utc']);conflict['inside_reporting_day']=inventory['scope_start']<=str(actual.astimezone(VN).date())<inventory['scope_end']
    readings=[dict(r,series_id=conflict['station'],observed_at_utc=actual,quality_status=r['qc']) for r in conflict['readings']]
    try:selected_provider(readings,'waqi',end_local=date.fromisoformat(inventory['scope_end']))
    except ValueError:conflict['selection_result']='rejected_ambiguous_revision'
    else:conflict['selection_result']='excluded_future_halo'
result=dict(scope_start=inventory['scope_start'],scope_end=inventory['scope_end'],conflicting_logical_observations=len(conflicts),conflicts=conflicts,policy='Reject ambiguous revisions; evidence only, no implicit collection-clock precedence')
print(json.dumps(result,indent=2))
