"""Read every canonical physical pin via the actual backend Trino adapter.

Prepare validation accepts a nonactivated copy only as an explicit pin context;
normal HistoryRepository.resolve continues rejecting unactivated publications.
"""
import argparse,json,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.repositories.history import HistoryRepository,SILVER,GOLD
from app.repositories.gold.client import TrinoClient
p=argparse.ArgumentParser();p.add_argument('--prepared',action='store_true');args=p.parse_args()
client=TrinoClient('http://127.0.0.1:8083',timeout=120)
repo=HistoryRepository(client)
if args.prepared:
    evidence=json.loads(Path('reports/consolidation/canonical-prepare.json').read_text())
    context={'publication_id':evidence['publication_id'],'snapshots':{q:v['snapshot'] for q,v in evidence['tables'].items()}}
else:context=repo.resolve()
report={'publication_id':context['publication_id'],'prepared':args.prepared,'tables':{}}
for name in sorted(SILVER|GOLD):
    start=time.monotonic();sql='SELECT count(*) rows FROM '+repo.pinned(context,name)
    report['tables'][name]={'rows':client.query(sql)[0]['rows'],'seconds':time.monotonic()-start,'sql':sql}
report['status']='passed'
Path('reports/consolidation/canonical-readers-'+('prepared' if args.prepared else 'active')+'.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'status':'passed','tables':len(report['tables']),'publication_id':context['publication_id']}))
