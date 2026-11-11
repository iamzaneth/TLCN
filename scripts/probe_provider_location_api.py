#!/usr/bin/env python3
"""Actual pinned Gold and ASGI compatibility for both Khánh Hòa request points."""
import json,sys,asyncio
from pathlib import Path
from datetime import datetime,timezone,timedelta
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from app.repositories.gold.client import TrinoClient
from app.repositories.history import HistoryRepository
from app.main import create_app
from app.core.config import Settings
from httpx import AsyncClient,ASGITransport

async def main():
    client=TrinoClient('http://172.20.0.8:8080',timeout=120);h=HistoryRepository(client);pub=h.resolve()
    points=client.query("SELECT s.series_id,l.location_id,l.province_id,l.latitude,l.longitude,l.metadata_json FROM "+h.pinned(pub,'dim_series')+' s JOIN '+h.pinned(pub,'dim_location')+" l ON s.location_id=l.location_id WHERE json_extract_scalar(l.metadata_json,'$.source_key')='khanh-hoa'")
    assert len(points)==2 and len({p['location_id'] for p in points})==2
    result=dict(publication=pub['publication_id'],points=points,api={})
    base=ROOT/'data/landing/providers/full-day-20261105/provider-manifests'
    expected_slots={}
    for run in json.loads((base/'inventory.json').read_text())['runs']:
        if run['source']!='api_ninjas':continue
        manifest=json.loads((base/run['manifest_relative_path']).read_text(),parse_float=Decimal)
        record=next(r for r in manifest['records'] if r['location_key']=='khanh-hoa')
        if record['outcome'] not in ('valid','partial'):continue
        slot=datetime.fromisoformat(run['scheduled_hour_utc'])
        if (slot+timedelta(hours=7)).date().isoformat()>='2026-11-06':continue
        key=(str(record['latitude']),str(record['longitude']),slot)
        assert key not in expected_slots
        from hashlib import sha256
        revision=sha256(json.dumps([run['run_id'],'khanh-hoa',record['payload_sha256']],sort_keys=True,separators=(',',':')).encode()).hexdigest()
        expected_slots[key]=(json.loads((base/record['raw_object_path']).read_text())['overall_aqi'],run['run_id'],revision)
    app=create_app(Settings(gold_trino_uri='http://172.20.0.8:8080'))
    async with AsyncClient(transport=ASGITransport(app=app),base_url='http://qa') as api:
        catalog=(await api.get('/api/gold/provider/history/catalog')).json()
        kh=[r for r in catalog['stations'] if r.get('source_station_key')=='khanh-hoa']
        assert len(kh)==2 and len({r['sampling_point_id'] for r in kh})==2
        assert len({r['location_label'] for r in kh})==2
        for point in points:
            params=dict(source='api_ninjas',pollutant='aqi',resolution='hourly',series_id=point['series_id'],limit=3)
            seen=[];publications=set()
            while True:
                response=await api.get('/api/gold/provider/history',params=params);assert response.status_code==200,response.text
                page=response.json();seen+=page['rows'];publications.add(page['published_timeline_id'])
                if not page['next_cursor']:break
                params['cursor']=page['next_cursor']
            assert publications=={pub['publication_id']}
            metadata=json.loads(point['metadata_json'])
            expected=sum(key[:2]==(metadata['request_latitude'],metadata['request_longitude']) for key in expected_slots)
            assert len(seen)==expected and len({r['period_start'] for r in seen})==expected
            assert all(r['observation_time'] is None and r.get('scheduled_at_utc') for r in seen)
            assert all(r['location_id']==point['location_id'] for r in seen)
            for row in seen:
                key=(metadata['request_latitude'],metadata['request_longitude'],datetime.fromisoformat(row['scheduled_at_utc']))
                expected_value,run_id,revision_id=expected_slots[key]
                assert row['value']==expected_value and row['run_id']==run_id and row['revision_id']==revision_id and row['observation_id']
            point['hourly_rows']=len(seen)
        response=await api.get('/api/gold/provider/history',params=dict(source='api_ninjas',pollutant='aqi',resolution='hourly',admin_code='56',limit=1000))
        assert response.status_code==200,response.text;rows=response.json()['rows']
        mapped=next(p for p in points if p['province_id']=='56')
        assert len(rows)==mapped['hourly_rows'] and {r['series_id'] for r in rows}=={mapped['series_id']}
        result['api']['province_filter']=dict(rows=len(rows),only_verified_request_point=True)
        response=await api.get('/api/dashboard',params=dict(source='api_ninjas',resolution='daily',start='2026-11-04',end='2026-11-05'));assert response.status_code==200,response.text
        dashboard=response.json();kh=[r for r in dashboard['dashboardTrendRecords'] if r['provinceCode']=='56']
        assert len(kh)==2
        # Independent native raw-slot daily arithmetic for point B, no Gold input.
        values=[]
        for run in json.loads((base/'inventory.json').read_text())['runs']:
            if run['source']!='api_ninjas':continue
            at=datetime.fromisoformat(run['scheduled_hour_utc'])
            if (at+timedelta(hours=7)).date().isoformat()!='2026-11-05':continue
            manifest=json.loads((base/run['manifest_relative_path']).read_text());record=next(r for r in manifest['records'] if r['location_key']=='khanh-hoa')
            if record['outcome'] not in ('valid','partial'):continue
            values.append(json.loads((base/record['raw_object_path']).read_text())['overall_aqi'])
        assert len(values)==24
        daily=next(r for r in kh if str(r['date'])[:10]=='2026-11-05')
        assert abs(daily['aqi']-sum(values)/len(values))<1e-10
        assert next(r for r in kh if str(r['date'])[:10]=='2026-11-04')['aqi'] is None
        result['api']['dashboard']=dict(province='56',point_b_eligible_daily_aqi=daily['aqi'],valid_raw_hours=24,partial_reconfiguration_day_aqi=None)
        response=await api.get('/api/gold/provinces/56/aqi-calendar',params=dict(source='api_ninjas',months=1,end='2026-11-30'));assert response.status_code==200,response.text
        calendar=response.json();assert calendar['valid_days']==1
        result['api']['calendar']=dict(valid_days=calendar['valid_days'],no_cross_point_average=True)
        for resolution in ('daily','monthly','yearly'):
            response=await api.get('/api/gold/provider/history',params=dict(source='api_ninjas',pollutant='aqi',resolution=resolution,series_id=mapped['series_id']))
            assert response.status_code==200,response.text
            page=response.json();assert page['rows'] and {r['series_id'] for r in page['rows']}=={mapped['series_id']}
            assert page['published_timeline_id']==pub['publication_id']
            result['api'][resolution]=dict(rows=len(page['rows']),point_series_retained=True)
    result['source_availability']=pub['source_availability'];result['status']='PASS'
    (ROOT/'reports/acceptance/provider-location-api.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(status='PASS',publication=pub['publication_id'],points=len(points),hourly_rows=[p['hourly_rows'] for p in points],checks=result['api'])))

if __name__=='__main__':asyncio.run(main())
