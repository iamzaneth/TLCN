"""Create an authoritative aggregate only from twenty verified file checkpoints."""
import hashlib
import json
from pathlib import Path
root=Path('data/landing/CAMS/EAC4')
output=Path('reports/clean-rebuild/grib-coverage-verified.json')
records=[]
paths=sorted(root.glob('*/*.grib'))
assert paths and all(len(list(root.glob(f'*/{year}.grib')))==20 for year in {p.stem for p in paths})
for path in paths:
    checkpoint=output.parent/'grib-file-checkpoints'/(path.parent.name+'-'+path.name+'.json')
    if not checkpoint.exists():raise ValueError('File audit still incomplete: '+str(path))
    record=json.loads(checkpoint.read_text())
    with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    assert digest==record['sha256'] and record['bytes']==path.stat().st_size
    records.append(record)
assert all(len({r['timestamp_sha256'] for r in records if Path(r['path']).stem==year})==1 for year in {p.stem for p in paths})
assert all(r['duplicate_timestamps']==0 for r in records)
temp=output.with_suffix('.partial')
temp.write_text(json.dumps(dict(files=records,complete=True,source='individually checkpointed and SHA256 reverified'),indent=2)+'\n')
temp.replace(output)
print('All annual twenty-field GRIB inventories verified')
