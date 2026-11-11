"""Exact request-point identities and complete legacy provider dependency migration.

Coordinates are finite decimal numbers from immutable request metadata. Equality
removes decimal trailing zeros only: no rounding, tolerance or proximity merging.
"""
from decimal import Decimal,InvalidOperation
from datetime import timedelta
from pathlib import Path
import json
import core
from sources import instant,VN

CONTRACT='provider-request-point-v1'
DATASET='api_ninjas/province_air_quality'

def canonical_coordinate(value,limit):
    if isinstance(value,bool) or value is None:raise ValueError('Request coordinates required for sampling identity')
    try:number=Decimal(str(value))
    except InvalidOperation:raise ValueError('Invalid request coordinate')
    if not number.is_finite() or abs(number)>limit:raise ValueError('Invalid request coordinate')
    # Decimal.normalize uses a precision context; fixed formatting preserves all
    # supplied digits even beyond its default precision.
    text=format(number,'f')
    if '.' in text:text=text.rstrip('0').rstrip('.')
    return '0' if number==0 else text

def point(record):
    lat=canonical_coordinate(record.get('latitude'),90);lon=canonical_coordinate(record.get('longitude'),180)
    key=str(record['location_key'])
    return core.identity(CONTRACT,DATASET,key,lat,lon),lat,lon

def target_key(source,key,record=None):
    return (source,str(key),point(record)[0]) if source=='api_ninjas' else (source,str(key))

def expand_reporting(inventory,base,end):
    original={(d['source'],str(d['source_key'])):d for d in inventory['reporting_inventory']}
    expanded=[d for d in inventory['reporting_inventory'] if d['source']!='api_ninjas'];points={}
    for run in inventory['runs']:
        if run['source']!='api_ninjas':continue
        path=base/run['manifest_relative_path']
        if core.checksum(path)!=run['manifest_sha256']:raise ValueError('Manifest hash mismatch')
        manifest=json.loads(path.read_text(),parse_float=Decimal);slot=instant(manifest['scheduled_hour_utc']);day=slot.astimezone(VN).date()
        if day>=end:continue
        for record in manifest['records']:
            key=str(record['location_key'])
            if ('api_ninjas',key) not in original:raise ValueError('Manifest target excluded from reporting inventory')
            pid,lat,lon=point(record);descriptor=original['api_ninjas',key]
            item=points.setdefault(pid,dict(descriptor,sampling_point_id=pid,latitude=float(lat),longitude=float(lon),
                _point_metadata=dict(identity_contract=CONTRACT,source_key=key,sampling_point_id=pid,
                    request_latitude=lat,request_longitude=lon,declared_province_name=record.get('province_name'),
                    collector_location_ids=[],interval_basis='observed_request_slots_not_lifetime'),_dates=[]))
            if record.get('province_name')!=item['_point_metadata']['declared_province_name']:
                raise ValueError('Conflicting administrative declaration for one request point')
            item['_dates'].append(day)
            if record.get('location_id'):item['_point_metadata']['collector_location_ids'].append(str(record['location_id']))
    for item in points.values():
        dates=item.pop('_dates');item['active_from']=str(min(dates));item['active_until']=str(max(dates)+timedelta(days=1))
        item['_point_metadata']['collector_location_ids']=sorted(set(item['_point_metadata']['collector_location_ids']))
        expanded.append(item)
    return expanded

def merge_point_metadata(previous,candidate):
    if previous is None:return
    old=json.loads(previous['metadata_json']);new=json.loads(candidate['metadata_json'])
    if old.get('identity_contract')!=CONTRACT:raise ValueError('Unexpected point identity contract')
    new['collector_location_ids']=sorted(set(old.get('collector_location_ids',[]))|set(new.get('collector_location_ids',[])))
    candidate['metadata_json']=core.encoded(new)

def verify_retained_evidence(retained,candidates):
    keys={(r['source_file_id'],r.get('run_id'),instant(r['time_start_utc']),r['metric']) for r in candidates}
    for row in retained:
        evidence=json.loads(row['lineage_json']).get('conflicting_source_records') if row['quality_status']=='conflict' else None
        evidence=evidence or [row]
        for record in evidence:
            key=(record['source_file_id'],record.get('run_id'),instant(row['time_start_utc']),row['metric'])
            if key not in keys:raise ValueError('Incomplete retained raw history: source/run/clock/metric evidence missing; no identity migration')

def migration_plan(spark,inventory,all_observations,start,end,request_slots=None):
    """Prove every retained old observation/day has frozen raw evidence first."""
    from pyspark.sql import functions as F
    known={str(d['source_key']) for d in inventory['reporting_inventory'] if d['source']=='api_ninjas'}
    locations={r['location_id']:r for r in core.rows(spark,'location')}
    legacy=[]
    for s in core.rows(spark,'series'):
        if s['dataset_id']!=DATASET:continue
        meta=json.loads(locations[s['location_id']]['metadata_json'])
        if meta.get('identity_contract')==CONTRACT:continue
        if meta.get('source_key') not in known:raise ValueError('Incomplete retained raw history: legacy provider source missing')
        legacy.append(s)
    if not legacy:return None
    ids=[s['series_id'] for s in legacy]
    old=spark.table(core.table('observation')).where(F.col('series_id').isin(ids)).limit(100001).collect()
    if len(old)>100000:raise ValueError('Retained provider migration exceeds bounded observation budget')
    files={r['source_file_id'] for r in all_observations}
    missing=sorted({r.source_file_id for r in old}-files)
    if missing:raise ValueError('Incomplete retained raw history: '+str(len(missing))+' observation source files missing; no identity migration')
    verify_retained_evidence([r.asDict(recursive=True) for r in old],all_observations)
    # Empty daily facts still have a reporting contract. Do not silently discard
    # dates absent from the complete frozen source inventory.
    request_days={(key,slot.astimezone(VN).date()) for key,slot in request_slots or []}
    if not request_days:request_days={(r['source_record'],r['local_date']) for r in all_observations}
    source_keys={s['series_id']:json.loads(locations[s['location_id']]['metadata_json'])['source_key'] for s in legacy}
    days=spark.table(core.table('aqi_daily')).where(F.col('series_id').isin(ids)).select('series_id','local_date').distinct().collect()
    if any((source_keys[r.series_id],r.local_date) not in request_days for r in days):raise ValueError('Incomplete retained raw reporting-day inventory')
    if days and (max(r.local_date for r in days)>=end or (max(r.local_date for r in days)-min(r.local_date for r in days)).days>=31):
        raise ValueError('Retained identity migration requires complete bounded history through requested end')
    return dict(contract=CONTRACT,old_series_ids=ids,old_location_ids=sorted({s['location_id'] for s in legacy}),
        retained_observations=len(old),retained_source_files=len({r.source_file_id for r in old}),
        retained_days=sorted(str(r.local_date) for r in days),complete_raw_history_verified=True)

def remove_legacy(spark,plan):
    if not plan:return
    from pyspark.sql import functions as F
    from incremental import reconcile
    ids=plan['old_series_ids']
    for name in ('observation','aqi_hourly','aqi_daily','aqi_period','metric_period','fact_pollutant_iaqi',
                 'fact_pollutant_measurement','fact_environmental_measurement','fact_data_quality','fact_regulatory_exceedance','series'):
        empty=spark.table(core.table(name)).limit(0)
        reconcile(spark,core.table(name),empty,core.KEYS[name],F.col('series_id').isin(ids))
    reconcile(spark,core.table('location'),spark.table(core.table('location')).limit(0),core.KEYS['location'],F.col('location_id').isin(plan['old_location_ids']))
