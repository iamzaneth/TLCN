#!/usr/bin/env python3
"""Verify the host Landing source checkpoint without Docker or a Bronze backup.

The default is read-only. --seal creates a new checkpoint only after an explicit
Bronze-to-Landing coverage proof; it never deletes sources or replaces a seal.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CHECKPOINT=ROOT/'reports/acceptance/landing-source-checkpoint-no-api.json'
REQUIRED=('CAMS/EAC4','waqi/historical','climate_trace/climate_trace_vietnam',
          'reference/vietnam_administrative_divisions','reference/vietnamese-provinces-database')
PROVIDER='providers/full-day-20261105'

def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'))

def inventory(root):
    root=Path(root)
    if root.is_symlink() or not root.is_dir():raise ValueError('Landing must be a real directory')
    result=[]
    for path in sorted(root.rglob('*')):
        if path.is_symlink():raise ValueError('Landing symlink forbidden: '+str(path))
        if path.is_file() and path.name!='.gitkeep':
            result.append(dict(path=path.relative_to(root).as_posix(),bytes=path.stat().st_size,sha256=digest(path)))
    if not result:raise ValueError('Landing contains no source files')
    return result

def bounded(root,relative):
    path=(root/relative)
    if Path(relative).is_absolute() or '..' in Path(relative).parts or path.is_symlink() or root.resolve() not in path.resolve().parents:
        raise ValueError('Source evidence path escapes its root')
    return path

def provider_inventory(root):
    base=root/PROVIDER/'provider-manifests'
    content=json.loads((base/'inventory.json').read_text());runs=content.get('runs',[])
    if content.get('version')!=1 or not runs or not content.get('reporting_inventory'):raise ValueError('Finalized provider inventory required')
    ids=set();counts={};payloads=0
    for run in runs:
        if run['run_id'] in ids:raise ValueError('Duplicate finalized provider run')
        ids.add(run['run_id'])
        manifest=bounded(base,run['manifest_relative_path'])
        if digest(manifest)!=run['manifest_sha256']:raise ValueError('Provider manifest SHA256 mismatch')
        data=json.loads(manifest.read_text())
        if data['source']!=run['source'] or data['collection_run_id']!=run['run_id']:raise ValueError('Provider manifest identity mismatch')
        clocks=[datetime.fromisoformat(value.replace('Z','+00:00')) for value in (data['scheduled_hour_utc'],run['scheduled_hour_utc'])]
        if any(clock.tzinfo is None for clock in clocks) or clocks[0]!=clocks[1]:raise ValueError('Provider scheduled clock mismatch')
        for item in data['records']:
            if item.get('raw_object_path'):
                if digest(bounded(base,item['raw_object_path']))!=item['payload_sha256']:raise ValueError('Provider raw SHA256 mismatch')
                payloads+=1
        counts[run['source']]=counts.get(run['source'],0)+1
    if set(counts)!={'waqi','api_ninjas'}:raise ValueError('Both frozen providers are required')
    return dict(root=PROVIDER,inventory_sha256=digest(base/'inventory.json'),runs=counts,payloads_verified=payloads,
                scope_start=content['scope_start'],scope_end=content['scope_end'])

def coverage_proof(path):
    proof=json.loads(path.read_text())
    if proof.get('status')!='PASS' or proof.get('unresolved_objects')!=[]:raise ValueError('Unresolved Bronze-to-Landing coverage')
    if sum(proof['classification_counts'].values())!=proof['bronze_objects']:raise ValueError('Incomplete Bronze coverage accounting')
    for record in proof['retained_provenance']:
        target=bounded(ROOT,record['path'])
        if digest(target)!=record['sha256']:raise ValueError('Retained ingestion provenance SHA256 mismatch')
    return proof

def seal(root,checkpoint,proof_path,retain_provider_history=True):
    files=inventory(root)
    for directory in REQUIRED:
        if not any(f['path'].startswith(directory+'/') for f in files):raise ValueError('Missing Landing dataset: '+directory)
    proof=coverage_proof(proof_path)
    if retain_provider_history:
        providers=provider_inventory(root)
    else:
        if (root/'providers').exists():raise ValueError('API history must be removed before sealing a no-API checkpoint')
        providers=dict(status='not_retained',acquisition='future_daily_dag',historical_replay_available=False,
                       historical_recovery_guaranteed=False)
    fingerprint=hashlib.sha256(encoded(files).encode()).hexdigest()
    if fingerprint!=proof['landing_files_sha256']:raise ValueError('Landing changed after coverage proof')
    result=dict(kind='landing_source_checkpoint',version=1,root=str(root.relative_to(ROOT)),files=files,
                source_files=len(files),source_bytes=sum(f['bytes'] for f in files),files_sha256=fingerprint,
                providers=providers,coverage_proof=str(proof_path.relative_to(ROOT)),coverage_proof_sha256=digest(proof_path),
                bronze_objects_accounted=proof['bronze_objects'],source_of_truth='Landing',bronze_backup_required=False,
                sealed_at=datetime.now(timezone.utc).isoformat())
    checkpoint.parent.mkdir(parents=True,exist_ok=True)
    with checkpoint.open('x') as stream:stream.write(json.dumps(result,indent=2)+'\n')
    return result

def verify_checkpoint(checkpoint=CHECKPOINT):
    if not checkpoint.is_file():raise ValueError('Landing source checkpoint missing; create verified coverage before resetting')
    expected=json.loads(checkpoint.read_text())
    if expected.get('kind')!='landing_source_checkpoint' or expected.get('version')!=1:raise ValueError('Invalid Landing checkpoint')
    root=bounded(ROOT,expected['root']);files=inventory(root)
    if files!=expected['files']:raise ValueError('Landing source inventory changed or is incomplete; inspect hashes before resetting')
    proof_path=bounded(ROOT,expected['coverage_proof'])
    if digest(proof_path)!=expected['coverage_proof_sha256']:raise ValueError('Coverage proof changed')
    proof=coverage_proof(proof_path)
    if expected['providers'].get('status')=='not_retained':
        if (root/'providers').exists():raise ValueError('Unsealed API history found in Landing')
        providers=expected['providers']
    else:providers=provider_inventory(root)
    if providers!=expected['providers']:raise ValueError('Frozen provider inventory changed')
    return dict(verified=True,status='PASS',source_of_truth='Landing',root=str(root),checkpoint=str(checkpoint),
                checkpoint_sha256=digest(checkpoint),source_files=len(files),source_bytes=sum(f['bytes'] for f in files),
                files_sha256=expected['files_sha256'],providers=providers,bronze_objects_accounted=proof['bronze_objects'],
                unresolved_objects=[],retained_provenance_files=len(proof['retained_provenance']),bronze_backup_required=False,
                checked_at=datetime.now(timezone.utc).isoformat())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--checkpoint',type=Path,default=CHECKPOINT)
    p.add_argument('--output',type=Path,default=ROOT/'reports/acceptance/landing-source-verification.json')
    p.add_argument('--seal',action='store_true');p.add_argument('--coverage-proof',type=Path)
    p.add_argument('--without-provider-history',action='store_true',help='Explicitly seal only retained static Landing sources; API collection remains pending')
    args=p.parse_args()
    if args.seal:
        if not args.coverage_proof:p.error('--seal requires --coverage-proof')
        seal(ROOT/'data/landing',args.checkpoint,args.coverage_proof.resolve(),retain_provider_history=not args.without_provider_history)
    elif args.without_provider_history:p.error('--without-provider-history requires --seal')
    result=verify_checkpoint(args.checkpoint)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))

if __name__=='__main__':main()
