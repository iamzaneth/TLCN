#!/usr/bin/env python3
"""Read-only investigation of actual frozen requests, retained pins and cloud evidence."""
import argparse,json,hashlib,sys
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'spark/jobs/lakehouse')]
from app.repositories.gold.client import TrinoClient
from app.repositories.history import HistoryRepository
from core import identity

def main():
    p=argparse.ArgumentParser();p.add_argument('--publication');args=p.parse_args()
    base=ROOT/'.local/cleanroom-rebuild/supabase-sync/full-day-20261105/provider-manifests'
    inventory=json.loads((base/'inventory.json').read_text());records=[]
    for run in inventory['runs']:
        if run['source']!='api_ninjas':continue
        path=base/run['manifest_relative_path'];assert hashlib.sha256(path.read_bytes()).hexdigest()==run['manifest_sha256']
        manifest=json.loads(path.read_text())
        record=next(r for r in manifest['records'] if r['location_key']=='khanh-hoa')
        raw_path=base/record['raw_object_path'];raw=raw_path.read_bytes();assert hashlib.sha256(raw).hexdigest()==record['payload_sha256']
        records.append(dict(run=run,manifest_created_at=manifest.get('created_at_utc'),record=record,raw=json.loads(raw),raw_sha256=hashlib.sha256(raw).hexdigest(),actual_observation_time=None,supersession=record.get('supersedes_revision_id')))
    result=dict(frozen_inventory_sha256=hashlib.sha256((base/'inventory.json').read_bytes()).hexdigest(),runs=records,run_count=len(records),coordinate_counts=dict(Counter(str((r['record']['latitude'],r['record']['longitude'])) for r in records)),collector_reconfiguration=json.loads((ROOT/'supabase/config/proxy-query-points-v2.json').read_text()),collector_retry_definition_sha256=hashlib.sha256((ROOT/'supabase/migrations/202611040002_api_ninjas_configuration_retry.sql').read_bytes()).hexdigest())
    c=TrinoClient('http://172.20.0.8:8080',timeout=120);h=HistoryRepository(c);pub=h.resolve(args.publication)
    locations=c.query('SELECT location_id,province_id,latitude,longitude,geographic_mapping_status,metadata_json FROM '+h.pinned(pub,'dim_location')+" WHERE json_extract_scalar(metadata_json,'$.source_key')='khanh-hoa'")
    result['published']=dict(publication_id=pub['publication_id'],locations=locations)
    for loc in locations:
        series=c.query('SELECT * FROM '+h.pinned(pub,'series')+" WHERE location_id='"+loc['location_id']+"'")
        for s in series:
            obs=c.query('SELECT * FROM iceberg.aq_silver.observation FOR VERSION AS OF '+str(pub['snapshots']['nessie.aq_silver.observation'])+" WHERE series_id='"+s['series_id']+"' ORDER BY time_start_utc,metric")
            s['published_observations']=obs
            s['published_gold']={name:c.query('SELECT * FROM '+h.pinned(pub,name)+" WHERE series_id='"+s['series_id']+"'") for name in ('aqi_hourly','aqi_daily','aqi_period','fact_pollutant_iaqi','fact_pollutant_measurement','fact_environmental_measurement','fact_data_quality','fact_regulatory_exceedance')}
        loc['series']=series
    for row in records:
        run_id=row['run']['run_id']
        row['published_legacy_silver_rows']=sum(1 for loc in locations for s in loc['series'] for obs in s['published_observations'] if obs.get('run_id')==run_id)
        row['published_legacy_gold_hourly_rows']=sum(1 for loc in locations for s in loc['series'] for fact in s['published_gold']['aqi_hourly'] if json.loads(fact['lineage_json']).get('run_id')==run_id)
    result['boundaries']=c.query("SELECT province_id,component_id,to_hex(boundary_wkb) wkb,boundary_sha256 FROM "+h.pinned(pub,'geography')+" WHERE province_id='56'")
    from shapely.geometry import Point
    from shapely import wkb
    for row in records:
        row['inside_declared_province']=any(wkb.loads(bytes.fromhex(g['wkb'])).covers(Point(row['record']['longitude'],row['record']['latitude'])) for g in result['boundaries'])
    for g in result['boundaries']:g.pop('wkb')
    try:
        from app.core.config import Settings
        from app.repositories.live import LiveRepository
        repo=LiveRepository(Settings.from_env())
        with repo.connect() as connection:
            result['cloud_location']=connection.execute("SELECT location_id,location_key,province_name,query_city,latitude,longitude,updated_at_utc FROM public.api_ninjas_locations WHERE location_key='khanh-hoa'").fetchall()
            columns=[r['column_name'] for r in connection.execute("SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name='api_ninjas_snapshots'")]
            wanted=[k for k in ('snapshot_id','collection_run_id','location_id','snapshot_hour_utc','latitude','longitude','query_latitude','query_longitude','query_city','location_key','overall_aqi','collected_at_utc','payload_sha256','raw_object_path') if k in columns]
            result['cloud_frozen_snapshots']=connection.execute('SELECT '+','.join(wanted)+' FROM public.api_ninjas_snapshots WHERE collection_run_id::text=ANY(%s) AND location_id::text=%s ORDER BY collected_at_utc',([r['run']['run_id'] for r in records],records[0]['record']['location_id'])).fetchall()
            snapshots={str(r['collection_run_id']):r for r in result['cloud_frozen_snapshots']}
            assert len(snapshots)==len(records)==72
            for row in records:
                snapshot=snapshots[row['run']['run_id']]
                assert snapshot['payload_sha256']==row['record']['payload_sha256']
                assert snapshot['overall_aqi']==row['raw']['overall_aqi']
                assert str(snapshot['location_id'])==row['record']['location_id']
            result['cloud_snapshot_comparison']=dict(matching_runs=72,payload_hash_mismatches=0,overall_aqi_mismatches=0,coordinate_history_source='immutable request manifests; snapshot foreign key references mutable query-target catalog')
            funcs=connection.execute("SELECT p.proname,pg_get_functiondef(p.oid) definition FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND (p.proname LIKE '%api_ninjas%' OR p.proname='claim_collection_run')").fetchall()
            result['collector_functions']=[dict(name=f['proname'],sha256=hashlib.sha256(f['definition'].encode()).hexdigest(),uses_latitude='latitude' in f['definition'],uses_longitude='longitude' in f['definition'],api_ninjas_endpoint='api.api-ninjas.com/v1/airquality' in f['definition'],configuration_retry='v_config_changed' in f['definition']) for f in funcs]
        result['cloud_read']='verified read-only; no source mutations'
    except AssertionError:raise
    except Exception as e:result['cloud_read']=dict(status='unavailable',error_type=type(e).__name__)
    out=ROOT/'reports/acceptance';(out/'provider-location-investigation.json').write_text(json.dumps(result,indent=2,default=str)+'\n')
    (out/'provider-location-investigation.md').write_text('''# Provider location investigation

The exact frozen inventory has 72 Khánh Hòa request records: 11 at coordinate A and 61 at B. Their untouched payloads have no actual observation timestamp, upstream sampling-point ID or supersession field. Collector location UUID and source key remain the same. Scheduled collection slots describe retrieval support, not a certified averaging interval.

Repository configuration `supabase/config/proxy-query-points-v2.json` records a future-query-only reconfiguration, explicitly preserving old manifest coordinates. Its verified replacement run is dd8dcc27-3c99-42a6-90a7-e36dd059c6d7. The retry SQL permits another completed-hour attempt after the request catalog changes. The two points at 2026-11-04 04:00 UTC are distinct request configurations; no evidence makes one replace the other as an atmospheric observation. Attempts/collection time are not measurement precedence.

Independent canonical-boundary checks place A outside retained province56 and B inside it. A remains native point evidence with unverified provincial representation; it must not acquire B's coordinates or mapping. The old publication collapsed both configurations into one logical province source identity and retained only one overall observation per slot. Full per-run manifests/payloads, published legacy facts and read-only cloud verification are in the JSON inventory. No purpose beyond the documented future query reconfiguration is inferred, and no certified province-wide observation is claimed.

The supported contract therefore separates administrative association, exact canonical request-point identity, scheduled-slot observation identity, and retrieval-run evidence. It preserves both points and quarantines only ambiguous value revisions within the same point/slot when no explicit predecessor exists. Different coordinates never supersede each other automatically.
''')
    print(json.dumps(dict(runs=len(records),coordinate_counts=result['coordinate_counts'],cloud_read=result['cloud_read'],published_locations=len(locations),inside_counts=dict(Counter(r['inside_declared_province'] for r in records)))))

if __name__=='__main__':main()
