"""Inventory all preserved local provider files, distinct from the bounded fixture."""
import hashlib
import json
from pathlib import Path
root=Path('data/supabase-sync')
files=[];inventories=[];by_source={}
for path in sorted(root.rglob('*')):
    if path.is_symlink():raise ValueError('Provider source symlink forbidden: '+str(path))
    if not path.is_file():continue
    with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    files.append(dict(path=path.relative_to(root).as_posix(),bytes=path.stat().st_size,sha256=digest))
    if path.name=='inventory.json':
        content=json.loads(path.read_text())
        runs=content.get('runs',[])
        for run in runs:
            entry=by_source.setdefault(run['source'],dict(runs={},scheduled_hours=set(),scopes=set()))
            entry['runs'].setdefault(run['run_id'],set()).add(run.get('manifest_sha256'))
            if run.get('scheduled_hour_utc'):entry['scheduled_hours'].add(run['scheduled_hour_utc'])
            if content.get('scope_start') and content.get('scope_end'):entry['scopes'].add((content['scope_start'],content['scope_end']))
        inventories.append(dict(path=path.relative_to(root).as_posix(),sha256=digest,
            scope_start=content.get('scope_start'),scope_end=content.get('scope_end'),
            source_availability=content.get('availability'),
            sources=sorted({r['source'] for r in runs}),runs=len(runs),
            scheduled_hours_utc=sorted({r.get('scheduled_hour_utc') for r in runs if r.get('scheduled_hour_utc')}),
            validation='file identity; finalized manifests/raw bytes validated separately for selected processing scope'))
output=Path('reports/clean-rebuild/provider-source-inventory.json')
summary={}
for source,entry in by_source.items():
    clocks=sorted(entry['scheduled_hours'])
    summary[source]=dict(unique_runs=len(entry['runs']),scheduled_hour_utc_range=[clocks[0],clocks[-1]] if clocks else None,
        scopes=sorted(entry['scopes']),conflicting_manifest_identities={k:sorted(v,key=str) for k,v in entry['runs'].items() if len(v)>1},
        temporal_resolution='scheduled hourly collection; actual observation times remain independent',
        actual_observation_coverage='not inferred from scheduled times; selected published scope independently checked')
output.write_text(json.dumps(dict(root=str(root),source_summary=summary,files=files,inventories=inventories,
    file_count=len(files),total_bytes=sum(f['bytes'] for f in files),
    unique_content_files=len({f['sha256'] for f in files}),remote_cloud_state='not reset or inventoried by this local scan'),indent=2)+'\n')
print('Provider files:',len(files),'inventories:',len(inventories))
