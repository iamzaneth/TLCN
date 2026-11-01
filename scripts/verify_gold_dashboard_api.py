import sys,json,asyncio,hashlib,time
sys.path.insert(0,'backend')
from app.main import create_app
from app.core.config import Settings
from httpx import AsyncClient,ASGITransport

def summary(body):
 for key in ['rows','dashboardTrendRecords','provinceSnapshots']:
  if key in body:
   rows=body[key];body[key+'_evidence']={'count':len(rows),'sha256':hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),'first':rows[:2],'last':rows[-2:]};del body[key]
 return body
async def main():
 out={}
 async with AsyncClient(transport=ASGITransport(app=create_app(Settings())),base_url='http://test') as c:
  for path in ['/api/dashboard','/api/admin/dashboard','/api/dashboard?resolution=daily&start=2025-12-31&end=2025-12-31']:
   t=time.monotonic();r=await c.get(path);body=r.json()
   if path=='/api/dashboard':
    m=body['metadata'];p=body['provinceSnapshots'][0]
   out[path]={'status':r.status_code,'seconds':time.monotonic()-t,'body':summary(body)}
  for path,params in [(f"/api/gold/provinces/{p['provinceCode']}/aqi-calendar",{'timeline_id':m['publishedTimelineId'],'compatibility_id':m['compatibilityId']}),('/api/gold/environmental',{'admin_code':p['provinceCode'],'release_id':m['publishedReleaseId'],'at':m['snapshotDate']})]:
   r=await c.get(path,params=params);out[path]={'status':r.status_code,'body':summary(r.json())}
 print({k:v['status'] for k,v in out.items()})
 open('reports/dashboard/gold-only/api-real.json','w').write(json.dumps(out,indent=2))
asyncio.run(main())
