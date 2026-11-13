#!/usr/bin/env python3
"""Read every GRIB message header; report actual coverage, never filename coverage."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import fcntl
import hashlib
import json
from pathlib import Path
import eccodes as ec


def inspect(path):
    times = Counter()
    signatures = Counter()
    count = 0
    with path.open('rb') as stream:
        while (handle := ec.codes_grib_new_from_file(stream)) is not None:
            try:
                stamp = datetime.strptime(str(ec.codes_get(handle, 'validityDate')) +
                                          str(ec.codes_get(handle, 'validityTime')).zfill(4), '%Y%m%d%H%M')
                times[stamp.replace(tzinfo=timezone.utc).isoformat()] += 1
                signature = tuple(str(ec.codes_get(handle, key)) for key in
                                  ('paramId', 'shortName', 'units', 'md5GridSection', 'typeOfLevel', 'level', 'stepType'))
                signatures[signature] += 1
                count += 1
            finally:
                ec.codes_release(handle)
    if not count:
        raise ValueError('Empty GRIB: ' + str(path))
    ordered = sorted(times)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), sha256=digest, bytes=path.stat().st_size, messages=count,
                first_valid_utc=ordered[0], last_valid_utc=ordered[-1],
                unique_timestamps=len(times), duplicate_timestamps=sum(n-1 for n in times.values()),
                timestamp_sha256=hashlib.sha256(json.dumps(ordered).encode()).hexdigest(),
                cadence_seconds=dict(Counter(str(int((datetime.fromisoformat(b)-datetime.fromisoformat(a)).total_seconds()))
                                             for a,b in zip(ordered, ordered[1:]))),
                signatures=[dict(zip(('param_id','short_name','native_unit','grid_md5','level_type','level','step_type'), key), messages=n)
                            for key,n in sorted(signatures.items())],
                validation_scope='all_message_headers; values validated by bounded scientific integration; not published coverage')

if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=Path('data/landing/CAMS/EAC4'))
    p.add_argument('--output', type=Path, required=True)
    args=p.parse_args()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    lock=args.output.with_suffix('.lock').open('w')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    cache=args.output.parent/'grib-file-checkpoints'
    cache.mkdir(exist_ok=True)
    paths=sorted(args.root.glob('*/*.grib'))
    years={p.stem for p in paths}
    if not years or any(len(list(args.root.glob(f'*/{year}.grib')))!=20 for year in years):
        raise ValueError('Expected twenty supported physical fields per year')
    expected=len(paths)
    previous=json.loads(args.output.read_text()).get('files',[]) if args.output.exists() else []
    cached={r['path']:r for r in previous}
    for checkpoint_file in cache.glob('*.json'):
        record=json.loads(checkpoint_file.read_text());cached[record['path']]=record
    results=[];pending=[]
    for path in paths:
        prior=cached.get(str(path))
        with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        if prior and prior['sha256']==digest and prior['bytes']==path.stat().st_size:
            results.append(prior)
            (cache/(path.parent.name+'-'+path.name+'.json')).write_text(json.dumps(prior,indent=2)+'\n')
            print('Verified checkpoint '+path.parent.name+'/'+path.name,flush=True)
        else:pending.append(path)
    def checkpoint():
        args.output.parent.mkdir(parents=True,exist_ok=True)
        temporary=args.output.with_suffix('.partial')
        complete=len(results)==expected and all(len({r['timestamp_sha256'] for r in results if Path(r['path']).stem==year})==1 for year in years)
        temporary.write_text(json.dumps(dict(files=sorted(results,key=lambda r:r['path']),complete=complete),indent=2)+'\n')
        temporary.replace(args.output)
    checkpoint()
    with ProcessPoolExecutor(max_workers=4) as pool:
        futures={pool.submit(inspect,path):path for path in pending}
        for future in as_completed(futures):
            result=future.result();results.append(result)
            source=Path(result['path']);cached_file=cache/(source.parent.name+'-'+source.name+'.json')
            temporary=cached_file.with_suffix('.partial')
            temporary.write_text(json.dumps(result,indent=2)+'\n');temporary.replace(cached_file)
            checkpoint()
            print(result['path'],result['messages'],flush=True)
    if any(len({r['timestamp_sha256'] for r in results if Path(r['path']).stem==year})!=1 for year in years):
        raise ValueError('Physical fields have different annual timestamp inventories')
