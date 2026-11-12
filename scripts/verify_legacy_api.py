"""Compare real pinned Gold repository output with public Historical API JSON."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trino',required=True)
    parser.add_argument('--backend-root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    sys.path.insert(0,str(args.backend_root))
    from fastapi.testclient import TestClient
    from app.core.config import Settings
    from app.main import create_app
    from app.repositories.history import HistoryRepository
    from app.repositories.gold.client import TrinoClient
    from app.repositories.base import DataSourceUnavailable
    class Dashboard:
        def get_dashboard(self,*args,**kwargs):raise DataSourceUnavailable('No live service in acceptance')
    client=TrinoClient(args.trino,timeout=120);history=HistoryRepository(client)
    publication=history.resolve()
    settings=Settings(gold_trino_uri=args.trino,live_database_url='')
    app=create_app(settings,Dashboard())
    cases={
        '/api/history/catalog':history.catalog,
        '/api/history/series?granularity=hourly&limit=100':lambda:history.history(granularity='hourly',limit=100),
        '/api/history/series?granularity=daily&limit=100':lambda:history.history(granularity='daily',limit=100),
        '/api/history/series?granularity=monthly&limit=100':lambda:history.history(granularity='monthly',limit=100),
        '/api/history/emissions':history.emissions,
        '/api/history/geography':history.geography,
        '/api/history/quality':history.quality,
        '/api/history/categories':history.categories,
    }
    checked=[]
    def comparable(path,value):
        # GROUP BY responses have no ordering contract. Preserve multiplicity
        # while comparing every field, rather than requiring Trino worker order.
        if path in ('/api/history/quality','/api/history/categories'):
            value=dict(value,rows=sorted(value['rows'],key=lambda row:json.dumps(row,sort_keys=True)))
        return value
    with TestClient(app) as api:
        for path,query in cases.items():
            expected=json.loads(json.dumps(query(),default=str))
            response=api.get(path)
            assert response.status_code==200,(path,response.status_code,response.text)
            assert comparable(path,response.json())==comparable(path,expected),'API/repository mismatch: '+path
            checked.append(dict(path=path,sha256=hashlib.sha256(json.dumps(expected,sort_keys=True).encode()).hexdigest()))
    assert history.resolve()['publication_id']==publication['publication_id'],'Publication changed during API parity check'
    result=dict(status='PASS',publication_id=publication['publication_id'],cases=checked,
        limitations='Real API versus pinned repository; scientific parity requires the separate source/Gold comparisons.')
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))


if __name__=='__main__':main()
