"""Read-only Trino validation of every retained Lakehouse publication reference."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.repositories.gold.client import TrinoClient
from app.repositories.history import HistoryRepository
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--trino',default='http://127.0.0.1:8083')
p.add_argument('--output',type=Path,default=Path('reports/gold/aq_lakehouse/refinement/retention-validation.json'))
a=p.parse_args()
c=TrinoClient(a.trino,timeout=120);h=HistoryRepository(c);head=h.resolve()
publications=c.query('SELECT publication_id,snapshots_json FROM iceberg.aq_gold.publication')
references={}
for publication in publications:
    for table,pin in json.loads(publication['snapshots_json']).items():
        assert table.startswith(('nessie.aq_silver.','nessie.aq_gold.'))
        references.setdefault(table,{}).setdefault(str(pin),[]).append(publication['publication_id'])
missing=[];readable=[]
for table,pins in references.items():
    _,namespace,name=table.split('.')
    available={str(r['snapshot_id']) for r in c.query('SELECT snapshot_id FROM iceberg.'+namespace+'."'+name+'$snapshots"')}
    missing += [dict(table=table,snapshot_id=pin) for pin in pins if pin not in available]
    for pin in pins:
        if pin not in available:continue
        count=c.query('SELECT count(*) n FROM '+table.replace('nessie.','iceberg.',1)+' FOR VERSION AS OF '+pin)[0]['n']
        readable.append(dict(table=table,snapshot_id=int(pin),rows=count))
archives=c.query("SELECT dataset_id,count(*) objects FROM "+h.pinned(head,'input_file')+" WHERE dataset_id IN ('platform/pipeline-definition','platform/input-inventory') GROUP BY dataset_id")
report=dict(current_publication=head['publication_id'],retained_publications=len(publications),protected_snapshots=sum(len(p) for p in references.values()),references=references,missing_references=missing,readable_snapshots=readable,definition_and_input_archives=archives,expiration_enabled=False)
a.output.parent.mkdir(parents=True,exist_ok=True)
a.output.write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({k:v for k,v in report.items() if k not in ('references','readable_snapshots')}))
assert not missing
assert len(readable)==report['protected_snapshots']
assert {r['dataset_id'] for r in archives}=={'platform/pipeline-definition','platform/input-inventory'}
