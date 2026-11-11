"""Read-only bounded Supabase -> local untouched raw/manifest staging.

No collectors, DB updates, Storage writes or configuration changes. Inventory is
re-read before local commit so concurrent source-run changes invalidate staging.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import date,datetime,time,timedelta,timezone
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import quote
from urllib.request import Request,urlopen
from urllib.error import URLError,HTTPError
from http.client import RemoteDisconnected
import time as retry_clock
import os
from types import SimpleNamespace
from urllib.parse import urlsplit,parse_qs,unquote

class SourceRepository:
    def __init__(self,url):self.url=url
    def connect(self):
        import psycopg2
        from psycopg2.extras import RealDictCursor
        u=urlsplit(self.url.removeprefix('jdbc:'));q=parse_qs(u.query)
        options=dict(host=u.hostname,port=u.port or 5432,dbname=u.path.strip('/') or 'postgres',user=unquote(u.username) if u.username else q.get('user',[''])[0],password=unquote(u.password) if u.password else q.get('password',[''])[0],sslmode='require',connect_timeout=15,options='-c default_transaction_read_only=on -c statement_timeout=60000')
        return psycopg2.connect(**options,cursor_factory=RealDictCursor)
    def runs(self,sql,params):
        with self.connect() as c:
            with c.cursor() as cursor:
                cursor.execute(sql,params);return [dict(r) for r in cursor.fetchall()]

def configuration():
    url=os.environ.get('LIVE_DATABASE_URL') or os.environ.get('AWS_CONNECTION_STRING','')
    key=os.environ.get('LIVE_SUPABASE_SERVICE_KEY') or os.environ.get('AWS_SECRET_KEY','')
    u=urlsplit(url.removeprefix('jdbc:'));q=parse_qs(u.query)
    user=unquote(u.username) if u.username else q.get('user',[''])[0]
    base=os.environ.get('LIVE_SUPABASE_URL') or ('https://'+user.removeprefix('postgres.')+'.supabase.co')
    return SimpleNamespace(live_database_url=url,live_supabase_url=base,live_service_key=key,live_storage_bucket=os.environ.get('SUPABASE_S3_BUCKET','raw-api'))

def stage(start,end,destination,source,cache_root=None):
    args=SimpleNamespace(start=start,end=end,destination=Path(destination));settings=configuration()
    from itertools import islice
    caches=[p.parent for p in islice(Path(cache_root).rglob('inventory.json'),128)] if cache_root else []
    if not 0<(args.end-args.start).days<=7:raise ValueError('Bounded 1..7 day source staging only')
    repo=SourceRepository(settings.live_database_url);root=args.destination
    vn=timezone(timedelta(hours=7));lo=datetime.combine(args.start,time(),vn)-timedelta(days=1);hi=datetime.combine(args.end,time(),vn)+timedelta(days=1)
    sql="SELECT run_id::text,source,status,manifest_object_path,manifest_sha256,scheduled_hour_utc,attempt_number,expected_records,successful_records,failed_records FROM public.collection_runs WHERE status IN ('succeeded','partial') AND source=%s AND scheduled_hour_utc >= %s AND scheduled_hour_utc < %s ORDER BY source,scheduled_hour_utc,run_id"
    runs=repo.runs(sql,(source,lo,hi))
    if not runs:
        # A verified empty DB selection is operational availability evidence,
        # never a synthetic measurement or authority to withdraw old records.
        if repo.runs(sql,(source,lo,hi)) != runs:
            raise ValueError('Finalized source-run inventory changed during staging; retry')
        result=dict(version=1,runs=[],reporting_inventory=[],source=source,
            scope_start=str(start),scope_end=str(end),
            availability='no_finalized_runs',selection_verified=True,
            checked_at_utc=datetime.now(timezone.utc).isoformat(),
            source_selection_sha256=hashlib.sha256(b'[]').hexdigest())
        root.mkdir(parents=True,exist_ok=True)
        temporary=root/'inventory.pending.json'
        temporary.write_text(json.dumps(result,indent=2)+'\n')
        temporary.replace(root/'inventory.json')
        return dict(staged_runs=0,raw_objects=0,source=source,availability='no_finalized_runs')
    print(json.dumps({'stage':'selected_finalized_runs','runs':len(runs)}),flush=True)
    base=settings.live_supabase_url
    if not settings.live_service_key:raise ValueError('Private raw Storage read credential unavailable')
    def fetch(path,digest):
        if path.startswith('/') or '..' in Path(path).parts or path.split('/')[0] not in ('waqi','api_ninjas'):raise ValueError('Unsafe provider raw path')
        target=root/path
        if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest()==digest:return json.loads(target.read_bytes()) if path.endswith('/manifest.json') else None
        for cache in caches:
            cached=cache/path
            if cached.is_file():
                body=cached.read_bytes()
                if hashlib.sha256(body).hexdigest()==digest:
                    target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(body)
                    return json.loads(body) if path.endswith('/manifest.json') else None
        url=base.rstrip('/')+'/storage/v1/object/authenticated/'+quote(settings.live_storage_bucket,safe='')+'/'+quote(path,safe='/')
        request=Request(url,headers={'apikey':settings.live_service_key,'Authorization':'Bearer '+settings.live_service_key})
        for attempt in range(4):
            try:
                with urlopen(request,timeout=20) as response:body=response.read(1048577)
                break
            except (URLError,RemoteDisconnected,TimeoutError):
                if attempt==3:raise
                retry_clock.sleep(.5*2**attempt)
        if len(body)>1048576 or hashlib.sha256(body).hexdigest()!=digest:raise ValueError('Storage byte/hash mismatch')
        data=json.loads(body) if path.endswith('/manifest.json') else None;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(body)
        return data
    inventory=[];objects={};targets={}
    for run in runs:
        manifest=fetch(run['manifest_object_path'],run['manifest_sha256'])
        if datetime.fromisoformat(manifest['scheduled_hour_utc'].replace('Z','+00:00'))!=run['scheduled_hour_utc']:raise ValueError('DB/manifest schedule mismatch')
        if any(manifest.get(k)!=run[k] for k in ('attempt_number','expected_records','successful_records','failed_records')):raise ValueError('DB/manifest count or attempt mismatch')
        if manifest['collection_run_id']!=run['run_id'] or manifest['source']!=run['source'] or manifest['status']!=run['status']:raise ValueError('Finalized DB/manifest mismatch')
        inventory.append(dict(run_id=run['run_id'],source=run['source'],status=run['status'],manifest_relative_path=run['manifest_object_path'],manifest_sha256=run['manifest_sha256'],
            scheduled_hour_utc=run['scheduled_hour_utc'].isoformat(),attempt_number=run['attempt_number'],expected_records=run['expected_records'],successful_records=run['successful_records'],failed_records=run['failed_records']))
        for record in manifest['records']:
            key=str(record['requested_source_uid'] if run['source']=='waqi' else record['location_key'])
            targets[run['source'],key]=record
            if record.get('raw_object_path') and (run['source']!='waqi' or record.get('raw_stored') is True):
                objects[record['raw_object_path']]=record['payload_sha256']
    print(json.dumps({'stage':'verified_manifests','objects_to_verify':len(objects)}),flush=True)
    pool=ThreadPoolExecutor(max_workers=8)
    try:
        futures=[pool.submit(fetch,*item) for item in objects.items()]
        for completed,future in enumerate(as_completed(futures),1):
            future.result()
            if completed%100==0:print(json.dumps({'stage':'verified_raw_objects','completed':completed,'total':len(objects)}),flush=True)
    except BaseException:
        pool.shutdown(wait=False,cancel_futures=True)
        raise
    else:pool.shutdown(wait=True)
    # Catalog active intervals are an explicit local reporting window for this
    # bounded reconciliation, never a claim about lifetime station activation.
    reporting=[]
    for (source,key),record in targets.items():
        reporting.append(dict(source=source,source_key=key,active_from=args.start.isoformat(),active_until=args.end.isoformat(),
            name=record.get('query_city') or key,latitude=record.get('latitude'),longitude=record.get('longitude'),
            mapping_status='unverified',inventory_policy='bounded-reconciliation-window-not-lifetime'))
    after=repo.runs(sql,(source,lo,hi))
    if after!=runs:raise ValueError('Finalized source-run inventory changed during staging; retry')
    result=dict(version=1,runs=inventory,reporting_inventory=reporting,scope_start=args.start.isoformat(),scope_end=args.end.isoformat(),
        source_selection_sha256=hashlib.sha256(json.dumps(runs,sort_keys=True,default=str).encode()).hexdigest())
    root.mkdir(parents=True,exist_ok=True)
    temporary=root/'inventory.pending.json'
    temporary.write_text(json.dumps(result,indent=2,default=str)+'\n')
    temporary.replace(root/'inventory.json')
    print(json.dumps({'staged_runs':len(runs),'verified_raw_objects':len(objects),'reporting_targets':len(reporting),
        'selection_sha256':result['source_selection_sha256'],'source_modified':False}))



    return dict(staged_runs=len(runs),raw_objects=len(objects),scope_start=str(start),scope_end=str(end),source=source)
