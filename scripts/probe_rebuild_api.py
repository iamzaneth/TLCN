"""Isolated ASGI API probes backed by the explicitly selected real Trino catalog.

Role dependency overrides are confined to this QA process, never production.
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.main import create_app
from app.core.config import Settings
from app.api.auth import current_profile
from httpx import ASGITransport, AsyncClient

async def main(args):
    app=create_app(Settings(gold_trino_uri=args.trino))
    paths=['/api/history/catalog','/api/history/series?start=2003-01-02&end=2003-01-03',
           '/api/history/quality','/api/history/geography',
           '/api/dashboard?source=cams&resolution=daily&start=2003-01-02&end=2003-01-02',
           '/api/expert/catalog','/api/admin/emissions/catalog']
    results=[]
    async with AsyncClient(transport=ASGITransport(app=app),base_url='http://rebuild-test') as client:
        # Real role dependencies must reject anonymous admin access.
        response=await client.get('/api/admin/emissions/catalog')
        assert response.status_code==401,response.text
        app.dependency_overrides[current_profile]=lambda:dict(id='isolated-qa',role='admin',is_active=True)
        for path in paths:
            start=time.perf_counter();response=await client.get(path)
            results.append(dict(path=path,status=response.status_code,seconds=time.perf_counter()-start))
    app.dependency_overrides.clear()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    expected=503 if args.state=='empty' else 200
    passed=all(row['status']==expected for row in results)
    args.output.write_text(json.dumps(dict(state=args.state,passed=passed,anonymous_admin_status=401,results=results),indent=2)+'\n')
    if not passed:raise AssertionError('API state mismatch; inspect '+str(args.output))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--trino',required=True)
    p.add_argument('--state',choices=['empty','published'],required=True)
    p.add_argument('--output',type=Path,required=True)
    asyncio.run(main(p.parse_args()))
