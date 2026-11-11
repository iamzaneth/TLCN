#!/usr/bin/env python3
"""Read-only coordinate-identity review of the frozen real acceptance inventory."""
import json,collections
from pathlib import Path
base=Path('.local/cleanroom-rebuild/supabase-sync/full-day-20261105/provider-manifests')
x=json.loads((base/'inventory.json').read_text());locations=collections.defaultdict(dict)
for run in x['runs']:
 if run['source']!='api_ninjas':continue
 manifest=json.loads((base/run['manifest_relative_path']).read_text())
 for record in manifest['records']:
  if record['outcome'] not in ('valid','partial'):continue
  key=record['location_key'];coords=(record.get('latitude'),record.get('longitude'))
  locations[key].setdefault(coords,[]).append(dict(run_id=run['run_id'],scheduled_hour_utc=run['scheduled_hour_utc'],manifest_sha256=run['manifest_sha256'],province_name=record.get('province_name')))
changes=[dict(source_key=key,positions=[dict(latitude=p[0],longitude=p[1],run_count=len(runs),first=sorted(runs,key=lambda r:r['scheduled_hour_utc'])[0],last=sorted(runs,key=lambda r:r['scheduled_hour_utc'])[-1]) for p,runs in positions.items()]) for key,positions in locations.items() if len(positions)>1]
result=dict(source='api_ninjas',frozen_inventory=str(base/'inventory.json'),identities_reviewed=len(locations),changed_location_identities=len(changes),changes=changes,contract='Location/mapping migration unsupported; guarded rejection before Silver writes. No fabricated coordinate precedence or disabled source integration.',blocks_actual_daily_dag=True)
Path('reports/acceptance/provider-location-conflicts.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k!='changes'}))
