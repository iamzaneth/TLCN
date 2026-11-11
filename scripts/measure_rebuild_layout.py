"""Read-only Iceberg file inventory for an explicitly selected Trino endpoint."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.repositories.gold.client import TrinoClient
from app.repositories.history import HistoryRepository
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--trino',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
c=TrinoClient(a.trino,timeout=120);pub=HistoryRepository(c).resolve();rows=[]
for qualified,pin in sorted(pub['snapshots'].items()):
    _,namespace,name=qualified.split('.')
    metrics=c.query('SELECT count(*) files,coalesce(sum(file_size_in_bytes),0) bytes FROM iceberg.'+namespace+'."'+name+'$files"')[0]
    rows.append(dict(table=qualified,publication_snapshot=pin,**metrics))
a.output.write_text(json.dumps(dict(publication_id=pub['publication_id'],scope='working-head data files; run with writers quiescent; excludes retained snapshots and metadata bytes',tables=rows),indent=2)+'\n')
print('Data files:',sum(r['files'] for r in rows),'bytes:',sum(r['bytes'] for r in rows))
