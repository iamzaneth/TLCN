"""Verified local copies of finalized provider manifests and untouched raw JSON.

Staging inventory is immutable for a batch; no collector or cloud writes occur.
Ambiguous revisions fail rather than silently applying collection-time precedence.
"""
from datetime import date,datetime,timedelta
from pathlib import Path
from decimal import Decimal
import json
import re
import unicodedata
from core import identity,encoded,checksum,rows,upsert,table
from sources import bronze,series_row,observation,instant,number,VN,UTC
from analytics import selected_provider,daily_provider


def safe_path(root,relative):
    path=(root/relative).resolve()
    if root.resolve() not in path.parents or path.is_symlink():raise ValueError('Provider object outside staged root')
    return path


def overall_quality(record,value):
    errors=record.get('validation_errors') or {}
    return 'ok' if (record.get('validation_status') in ('valid','partial') and value is not None
        and not any(k in errors for k in ('aqi','overall_aqi'))) else 'missing'


def validate_location_dependency(previous,candidate):
    fields=('latitude','longitude','province_id','mapping_status')
    if previous and tuple(previous.get(k) for k in fields)!=tuple(candidate.get(k) for k in fields):
        raise ValueError('Provider geographic mapping changed: explicit complete dependent location migration required; no partial publication')


def prepare(spark,root,batch,start,end,policies,source_filter='all'):
    """Verify Bronze and normalize every revision, without writing Silver/Gold."""
    if end>datetime.now(VN).date():raise ValueError('Finalized daily output excludes ongoing local days')
    base=Path(root)/'provider-manifests';inventory=json.loads((base/'inventory.json').read_text())
    if inventory.get('scope_start')!=start.isoformat() or inventory.get('scope_end')!=end.isoformat():raise ValueError('Staged reporting scope differs from requested local dates')
    from quality import unavailable_source
    availability=unavailable_source(inventory,source_filter,policies.get('availability',{}))
    if availability is not None:
        file_id=bronze(spark,base/'inventory.json','platform/source-availability',batch,availability)
        return dict(availability=availability,availability_file_id=file_id,verified_runs=0,
                    selected_hours=0,daily_rows=0,affected_dates=[])
    if inventory.get('version')!=1 or not inventory.get('runs') or not inventory.get('reporting_inventory'):raise ValueError('Finalized runs and reporting intervals required')
    if source_filter!='all':
        inventory['runs']=[r for r in inventory['runs'] if r['source']==source_filter]
        inventory['reporting_inventory']=[r for r in inventory['reporting_inventory'] if r['source']==source_filter]
    if not inventory['runs'] or not inventory['reporting_inventory']:raise ValueError('Selected provider has no verified run/reporting inventory')
    from provider_locations import expand_reporting,target_key,merge_point_metadata,migration_plan,remove_legacy
    reporting=expand_reporting(inventory,base,end)
    descriptors={};locations={};all_obs=[];component_obs=[];source_by_series={};seen_runs=set();input_hashes={};by_source_key={};record_metadata={}
    for descriptor in reporting:
        source=descriptor['source'];key=str(descriptor['source_key'])
        target=(source,key,descriptor['sampling_point_id']) if source=='api_ninjas' else (source,key)
        if source not in ('waqi','api_ninjas') or target in by_source_key:raise ValueError('Invalid/duplicate reporting identity')
        dataset='waqi/live' if source=='waqi' else 'api_ninjas/province_air_quality'
        loc=descriptor['sampling_point_id'] if source=='api_ninjas' else identity(dataset,key);method=source+'-provider-reported-v1'
        s=series_row(dataset,source,loc,'station' if source=='waqi' else 'province',method,'provider',
            'station_point' if source=='waqi' else 'city_proxy','provider_snapshot','station_reference' if source=='waqi' else 'proxy_estimate',
            date.fromisoformat(descriptor['active_from']),date.fromisoformat(descriptor['active_until']) if descriptor.get('active_until') else None)
        descriptors[s['series_id']]=s;source_by_series[s['series_id']]=source;by_source_key[target]=s
        locations[loc]=dict(location_id=loc,location_grain=s['location_grain'],name=descriptor['name'],
            province_id=descriptor.get('province_id'),latitude=number(descriptor.get('latitude')),longitude=number(descriptor.get('longitude')),
            mapping_status=descriptor.get('mapping_status','unverified'),spatial_representation=s['spatial_representation'],metadata_json=encoded(descriptor.get('_point_metadata',{'source_key':key})))
    previous_locations={r['location_id']:r for r in rows(spark,'location') if r['location_id'] in locations}
    observed_positions={};request_slots=set()
    for locid,location in locations.items():
        old=previous_locations.get(locid)
        if source_by_series[next(sid for sid,s in descriptors.items() if s['location_id']==locid)]=='api_ninjas':merge_point_metadata(old,location)
        if old and location['latitude'] is None and location['longitude'] is None:
            for key in ('latitude','longitude','province_id','mapping_status'):location[key]=old[key]
    from shapely import wkb
    from shapely.geometry import Point
    from shapely.ops import unary_union
    geography={};province_names={}
    for boundary in rows(spark,'geography'):
        geography.setdefault(boundary['province_id'],[]).append(wkb.loads(bytes(boundary['boundary_wkb'])))
        province_names[boundary['province_id']]=boundary['name']
    geography={code:unary_union(parts) for code,parts in geography.items()}
    for run in inventory['runs']:
        source=run['source'];run_id=run['run_id']
        if source not in ('waqi','api_ninjas') or run['status'] not in ('succeeded','partial'):raise ValueError('Ineligible provider run')
        if run_id in seen_runs:raise ValueError('Duplicate finalized run inventory')
        seen_runs.add(run_id)
        # Reuse the existing byte-level Bronze validator: run status/attempt,
        # schedule, outcome counts, target uniqueness, raw paths and all hashes.
        import sys
        from provider_manifest import verified_manifest
        verified=dict(run,scheduled_hour_utc=instant(run['scheduled_hour_utc']),manifest_object_path=run['manifest_relative_path'])
        verified_objects=verified_manifest(verified,source,'','',landing_root=base/source)
        dataset='waqi/live' if source=='waqi' else 'api_ninjas/province_air_quality'
        for object_path,_,_ in verified_objects:
            bronze(spark,safe_path(base,object_path),dataset,batch,{'run_id':run_id,'manifest_sha256':run['manifest_sha256']})
        path=safe_path(base,run['manifest_relative_path'])
        if checksum(path)!=run['manifest_sha256']:raise ValueError('Manifest hash mismatch')
        manifest=json.loads(path.read_text(),parse_float=Decimal);scheduled=instant(manifest['scheduled_hour_utc'])
        if scheduled.minute or scheduled.second or scheduled.microsecond:raise ValueError('Provider scheduled clock must be an aligned UTC hour')
        if manifest['source']!=source or manifest['collection_run_id']!=run_id or manifest['status']!=run['status']:raise ValueError('Manifest identity mismatch')
        if len(manifest['records'])!=manifest['expected_records']:raise ValueError('Manifest record inventory mismatch')
        dataset='waqi/live' if source=='waqi' else 'api_ninjas/province_air_quality'
        bronze(spark,path,dataset,batch);input_hashes[run_id]=run['manifest_sha256']
        for record in manifest['records']:
            if any(record.get(key) not in (None,False,'') for key in ('withdrawn','tombstone','is_deleted','deleted_at','operation','action')):
                raise ValueError('Unsupported provider withdrawal/mutation contract; no partial publication')
            key=str(record['requested_source_uid'] if source=='waqi' else record['location_key'])
            if source=='api_ninjas' and scheduled.astimezone(VN).date()>=end:continue
            target=target_key(source,key,record)
            if target not in by_source_key:raise ValueError('Manifest target excluded from reporting inventory')
            s=by_source_key[target]
            if source=='api_ninjas':request_slots.add((key,scheduled))
            if record.get('outcome') not in ('valid','partial'):
                # Failed attempt is not a withdrawal of a previously accepted reading.
                continue
            raw_path=safe_path(base,record['raw_object_path'])
            if checksum(raw_path)!=record['payload_sha256']:raise ValueError('Raw provider SHA mismatch')
            file_id=bronze(spark,raw_path,dataset,batch,{'run_id':run_id,'manifest_sha256':run['manifest_sha256']})
            raw=json.loads(raw_path.read_text());collected=instant(record['collected_at_utc'])
            if source=='waqi':
                data=raw.get('data')
                if raw.get('status')!='ok' or not isinstance(data,dict) or str(data.get('idx'))!=key:raise ValueError('WAQI source identity mismatch')
                at=instant(data['time']['iso']);value=number(data.get('aqi'));components=data.get('iaqi') or {}
            else:at=scheduled;value=number(raw.get('overall_aqi'));components=raw
            location=locations[s['location_id']]
            coords=(data.get('city') or {}).get('geo') if source=='waqi' else [record.get('latitude'),record.get('longitude')]
            if isinstance(coords,list) and len(coords)==2 and all(v is not None for v in coords):
                latitude,longitude=map(float,coords)
                if not -90<=latitude<=90 or not -180<=longitude<=180:raise ValueError('Invalid provider coordinates')
                point=Point(longitude,latitude);matches=[code for code,geom in geography.items() if geom.covers(point)]
                mapped=matches[0] if len(matches)==1 else None
                status='verified' if mapped else 'unverified'
                if source=='api_ninjas':
                    def canonical_name(value):
                        value=unicodedata.normalize('NFKD',str(value).lower().replace('đ','d'))
                        value=''.join(c for c in value if not unicodedata.combining(c))
                        return re.sub(r'^(tinh|thanh pho)\s+','',re.sub(r'[^a-z0-9]+',' ',value).strip())
                    declared=record.get('province_name')
                    expected=[code for code,name in province_names.items() if canonical_name(name)==canonical_name(declared)] if declared else []
                    if len(expected)!=1 or mapped!=expected[0]:
                        status='mismatch' if expected and mapped else 'unverified';mapped=None
                location.update(latitude=latitude,longitude=longitude,province_id=mapped,mapping_status=status)
                positions=observed_positions.setdefault(s['location_id'],set())
                positions.add((latitude,longitude,mapped,status))
                if len(positions)>1:raise ValueError('Provider geographic mapping changed inside raw inventory; explicit location migration required')
            if source=='waqi':location['name']=(data.get('city') or {}).get('name') or location['name']
            status=overall_quality(record,value)
            if value is not None and (value<0 or not value.is_integer()):raise ValueError('Invalid provider overall AQI')
            row=observation(s['series_id'],'aqi',at,at.astimezone(VN).date(),'hourly',value,'AQI',file_id,key,batch,
                observed_at_utc=at if source=='waqi' else None,scheduled_at_utc=scheduled,collected_at_utc=collected,
                run_id=run_id,quality_status=status)
            row['revision_id']=identity(run_id,key,record['payload_sha256'])
            record_metadata[row['revision_id']]=dict(record,source_file=str(raw_path.relative_to(base/source)),
                source_file_sha256=record['payload_sha256'],source_timezone=(data['time'].get('tz') if source=='waqi' else None),
                dominant_pollutant=(data.get('dominentpol') if source=='waqi' else None))
            # Explicit correction metadata is optional; absence does not authorize conflicts.
            row['supersedes_revision_id']=record.get('supersedes_revision_id');all_obs.append(row)
            mappings={'pm25':'PM2.5','pm10':'PM10','co':'CO','no2':'NO2','so2':'SO2','o3':'O3'}
            errors=record.get('validation_errors') or {}
            for pollutant,native_key in mappings.items():
                item=components.get(pollutant if source=='waqi' else native_key) or {}
                rejected=pollutant in errors or native_key in errors or (source=='api_ninjas' and pollutant+'_aqi' in errors)
                component=number(item.get('v' if source=='waqi' else 'aqi')) if not rejected else None
                if component is not None and component<0:raise ValueError('Invalid negative provider pollutant IAQI')
                part=observation(s['series_id'],'iaqi_'+pollutant,at,at.astimezone(VN).date(),'hourly',component,'AQI',file_id,key,batch,
                    observed_at_utc=at if source=='waqi' else None,scheduled_at_utc=scheduled,collected_at_utc=collected,run_id=run_id,
                    **({'missing_reason':'provider_invalid'} if rejected else {}))
                part['revision_id']=identity(row['revision_id'],part['metric']);component_obs.append(part)
                if source=='api_ninjas':
                    rejected_native=pollutant in errors or native_key in errors or pollutant+'_concentration' in errors
                    native=number(item.get('concentration')) if not rejected_native else None
                    if item.get('unit') not in (None,'µg/m³','μg/m³','µg/m3','ug/m3'):
                        raise ValueError('API Ninjas concentration unit conflicts with source contract')
                    # /v1/airquality documents all six concentrations in µg/m³.
                    part=observation(s['series_id'],'concentration_'+pollutant,at,at.astimezone(VN).date(),'hourly',native,'µg/m³',file_id,key,batch,
                        observed_at_utc=None,scheduled_at_utc=scheduled,collected_at_utc=collected,run_id=run_id,native_value=native,native_unit='µg/m³',
                        quality_status='ok' if native is not None else 'missing')
                    part['revision_id']=identity(row['revision_id'],part['metric'])
                    component_obs.append(part)
            if source=='waqi':
                for name in ('t','h','p','w','wd'):
                    native=number((components.get(name) or {}).get('v'))
                    part=observation(s['series_id'],'weather_'+name,at,at.astimezone(VN).date(),'hourly',None,None,file_id,key,batch,
                        observed_at_utc=at,scheduled_at_utc=scheduled,collected_at_utc=collected,run_id=run_id,native_value=native,native_unit=None,
                        quality_status='native_unit_unverified',missing_reason='unit_contract_unapproved')
                    part['revision_id']=identity(row['revision_id'],part['metric'])
                    component_obs.append(part)

    return dict(inventory=inventory,descriptors=descriptors,locations=locations,
        all_obs=all_obs,component_obs=component_obs,source_by_series=source_by_series,
        seen_runs=sorted(seen_runs),input_hashes=input_hashes,request_slots=sorted(request_slots),record_metadata=record_metadata)


def materialize(spark,prepared,batch,start,end,policies):
    """Apply the existing Gold revision policy to normalized Silver evidence."""
    from provider_locations import migration_plan,remove_legacy
    inventory=prepared['inventory'];descriptors=prepared['descriptors'];locations=prepared['locations']
    all_obs=prepared['all_obs'];component_obs=prepared['component_obs']
    source_by_series=prepared['source_by_series'];seen_runs=prepared['seen_runs']
    input_hashes=prepared['input_hashes'];request_slots=prepared['request_slots']
    previous_locations={r['location_id']:r for r in rows(spark,'location') if r['location_id'] in locations}
    # Resolve every source identity before selecting an hourly slot. Persisting
    # only a batch's latest sample loses older identities across chunk layouts.
    parts_by_revision={}
    for part in component_obs:
        parts_by_revision.setdefault((part['series_id'],part['source_file_id'],part['time_start_utc']),[]).append(part)
    for row in all_obs:
        parts=parts_by_revision.get((row['series_id'],row['source_file_id'],row['time_start_utc']),[])
        from quality import component_signature
        lineage=json.loads(row['lineage_json']);lineage['provider_signature']=component_signature(parts)
        row['lineage_json']=encoded(lineage)
    groups={}
    for row in all_obs:groups.setdefault(row['observation_id'],[]).append(row)
    selected=[];conflicts=[]
    for group in groups.values():
        source=source_by_series[group[0]['series_id']]
        selected.extend(selected_provider(group,source,end_local=end,
            conflict_policy=policies['correction']['ambiguous_conflict'],conflicts=conflicts))
    canonical=[]
    for _,_,row in selected:
        row=dict(row);row.pop('supersedes_revision_id',None);canonical.append(row)
    # Compare against committed logical observations: exact retries are idempotent;
    # changed payloads need an explicit supersession edge in the staged raw contract.
    from pyspark.sql import functions as F
    predecessors=[(r['supersedes_revision_id'],r['observation_id']) for r in all_obs if r.get('supersedes_revision_id')]
    if predecessors:
        retained=spark.table(table('observation')).where((F.col('metric')=='aqi') & F.col('revision_id').isin(sorted({parent for parent,_ in predecessors}))).limit(100001).collect()
        if len(retained)>100000:raise ValueError('Provider predecessor lookup exceeds bounded budget')
        inventory_revisions={r['revision_id']:r['observation_id'] for r in all_obs}
        # Complete raw history already maps predecessors into the candidate
        # point identities. Legacy flat identities must not overwrite it.
        for r in retained:inventory_revisions.setdefault(r.revision_id,r.observation_id)
        for parent,observation_id in predecessors:
            if parent not in inventory_revisions:raise ValueError('Missing verified provider predecessor; no fabricated supersession')
            if parent in inventory_revisions and inventory_revisions[parent]!=observation_id:
                raise ValueError('Cross-identity/timestamp provider supersession requires an explicit migration contract; no partial publication')
    candidates=[r['observation_id'] for r in canonical]
    previous=spark.table(table('observation')).where((F.col('metric')=='aqi') & (F.col('granularity')=='hourly') & F.col('observation_id').isin(candidates))
    if canonical:
        times=[r['time_start_utc'] for r in canonical]
        previous=previous.where((F.col('time_start_utc')>=F.lit(min(times))) & (F.col('time_start_utc')<=F.lit(max(times))))
    old_rows=previous.limit(100001).collect() if candidates else []
    if len(old_rows)>100000:raise ValueError('Provider correction lookup exceeds bounded budget')
    committed={r.observation_id:r.asDict(recursive=True) for r in old_rows}
    # Existing publications predate the bundle signature. Recover it from their
    # canonical component evidence before comparing, never from a newer payload.
    for old in committed.values():
        lineage=json.loads(old['lineage_json'])
        if old['quality_status']!='conflict' and 'provider_signature' not in lineage:
            previous_parts=spark.table(table('observation')).where((F.col('series_id')==old['series_id']) &
                (F.col('time_start_utc')==F.lit(old['time_start_utc'])) & (F.col('metric')!='aqi')).limit(101).collect()
            if len(previous_parts)>100:raise ValueError('Provider signature migration exceeds metric budget')
            lineage['provider_signature']=component_signature([r.asDict(recursive=True) for r in previous_parts])
            old['lineage_json']=encoded(lineage)
    events=[]
    for idx,row in enumerate(canonical):
        old=committed.get(row['observation_id'])
        from quality import committed_revision
        row=committed_revision(old,row,policies['correction']['ambiguous_conflict'])
        # Spark returns UTC timestamps without tzinfo. A retained winner or
        # quarantine anchor can therefore differ from raw UTC-aware timestamps
        # in Python equality, silently excluding its component templates.
        # Normalize before matching components; preserve all source identities.
        for clock in ('time_start_utc','observed_at_utc','scheduled_at_utc','collected_at_utc'):
            if row.get(clock) is not None:row[clock]=instant(row[clock])
        row.pop('supersedes_revision_id',None)
        canonical[idx]=row
        if row['quality_status']=='conflict':
            conflicts.append(dict(series_id=row['series_id'],revision_id=row['revision_id'],status='quarantine'))
        if old is None or old['revision_id']!=row['revision_id']:
            slot=instant(row['time_start_utc']).replace(minute=0,second=0,microsecond=0)
            events.append(dict(event_id=identity(row['observation_id'],row['revision_id']),dataset_id=descriptors[row['series_id']]['dataset_id'],
                observation_id=row['observation_id'],old_slot_utc=instant(old['time_start_utc']).replace(minute=0,second=0,microsecond=0) if old else None,
                new_slot_utc=slot,operation='quarantine' if row['quality_status']=='conflict' else 'correction' if old else 'insert',revision_id=row['revision_id'],batch_id=batch,metadata_json=row['lineage_json']))
    plan=migration_plan(spark,inventory,all_obs+component_obs,start,end,request_slots) if any(r['source']=='api_ninjas' for r in inventory['runs']) else None
    for locid,location in locations.items():validate_location_dependency(previous_locations.get(locid),location)
    # Daily catalog sync must extend known reporting evidence, never shrink a
    # station to the newest ingestion window.
    existing={r['series_id']:r for r in rows(spark,'series') if r['series_id'] in descriptors}
    for sid,descriptor in descriptors.items():
        old=existing.get(sid)
        if old:
            descriptor['active_from']=min(d for d in (old['active_from'],descriptor['active_from']) if d is not None)
            descriptor['active_until']=None if old['active_until'] is None or descriptor['active_until'] is None else max(old['active_until'],descriptor['active_until'])
        observed=[r['local_date'] for r in canonical if r['series_id']==sid and r['local_date']<end]
        if observed:descriptor['active_from']=min(descriptor['active_from'],min(observed))
    remove_legacy(spark,plan)
    upsert(spark,'location',list(locations.values()));upsert(spark,'series',list(descriptors.values()))
    upsert(spark,'observation',canonical)
    # Components follow the accepted overall revision, so retries cannot multiply
    # six pollutant rows or supersede an unrelated overall observation.
    selected_inputs={(r['series_id'],r['source_file_id'],r['time_start_utc'],r['run_id']) for r in canonical if r['quality_status']!='conflict'}
    parts={r['observation_id']:r for r in component_obs if (r['series_id'],r['source_file_id'],r['time_start_utc'],r['run_id']) in selected_inputs}
    # Use the complete component contract for a quarantine even on first
    # ingestion; full and cross-batch conflicts must produce the same rows.
    for quarantined in (r for r in canonical if r['quality_status']=='conflict'):
        templates=[r for r in component_obs if r['series_id']==quarantined['series_id'] and r['time_start_utc']==quarantined['time_start_utc']]
        for template in templates:
            part=dict(template)
            part.update(value=None,native_value=None,native_unit='AQI' if part['metric'].startswith('iaqi_') else None,quality_status='conflict',missing_reason='ambiguous_source_revisions',
                source_file_id=quarantined['source_file_id'],run_id=None,collected_at_utc=None,
                scheduled_at_utc=quarantined['scheduled_at_utc'],
                revision_id=identity(quarantined['revision_id'],part['metric']),lineage_json=quarantined['lineage_json'])
            parts[part['observation_id']]=part
    upsert(spark,'observation',list(parts.values()));upsert(spark,'change_event',events)
    # Complete lane/day replacement: all inventory members are rebuilt, not only
    # stations that happened to have selected observations in this batch.
    affected={};day=start
    while day<end:
        affected[day]={sid for sid,s in descriptors.items() if s['active_from']<=day and (s['active_until'] is None or day<s['active_until'])};day+=timedelta(days=1)
    changed_ids={e['observation_id'] for e in events}
    for row in canonical:
        day=instant(row['time_start_utc']).astimezone(VN).date()
        if (source_by_series[row['series_id']]=='waqi' or row['observation_id'] in changed_ids) and day<end and day<datetime.now(VN).date():affected.setdefault(day,set()).add(row['series_id'])
    if len(affected)>64:raise ValueError('Too many sparse affected dates; split source reconciliation')
    hourly=[];daily=[];component_hours=[]
    for day,sids in sorted(affected.items()):
        lo=datetime.combine(day,datetime.min.time(),VN).astimezone(UTC);hi=lo+timedelta(days=1)
        scope=spark.table(table('observation')).where((F.col('granularity')=='hourly') & (F.col('metric')=='aqi') & F.col('series_id').isin(list(sids)) & (F.col('time_start_utc')>=F.lit(lo)) & (F.col('time_start_utc')<F.lit(hi)))
        completed=scope.limit(100001).collect()
        if len(completed)>100000:raise ValueError('Provider daily scope exceeds bounded driver budget')
        complete=[r.asDict(recursive=True) for r in completed];selected=[]
        for source in ('waqi','api_ninjas'):
            selected.extend(selected_provider([r for r in complete if source_by_series[r['series_id']]==source],source))
        accepted={(r['series_id'],r['time_start_utc']):slot for _,slot,r in selected}
        sample_parts=spark.table(table('observation')).where((F.col('metric').startswith('iaqi_')) & F.col('series_id').isin(list(sids)) & (F.col('time_start_utc')>=F.lit(lo)) & (F.col('time_start_utc')<F.lit(hi))).limit(600001).collect()
        if len(sample_parts)>600000:raise ValueError('Provider component scope exceeds bounded budget')
        day_components=[]
        for sample in sample_parts:
            part=sample.asDict(recursive=True);key=(part['series_id'],part['time_start_utc'])
            if key not in accepted:continue
            slot=accepted[key];valid=part['value'] is not None and part['quality_status']=='ok'
            day_components.append(dict(series_id=part['series_id'],metric=part['metric'],granularity='hourly',
                period_start_utc=slot,period_end_utc=slot+timedelta(hours=1),value=part['value'],unit='AQI',sum_value=part['value'],
                valid_samples=int(valid),expected_samples=1,minimum=part['value'],maximum=part['value'],quality_status=part['quality_status'],
                aggregation_policy='native_hourly_provider_component',lineage_json=part['lineage_json']))
        from core import frame,KEYS
        from incremental import reconcile
        day_scope=F.col('series_id').isin(list(sids)) & (F.col('period_start_utc')>=F.lit(lo)) & (F.col('period_start_utc')<F.lit(hi)) & (F.col('granularity')=='hourly') & (F.col('unit')=='AQI')
        reconcile(spark,table('metric_period'),frame(spark,'metric_period',day_components),KEYS['metric_period'],day_scope)
        component_hours.extend(day_components)
        inventory=[]
        for sid in sids:
            descriptor=dict(descriptors[sid],active_from=day,active_until=day+timedelta(days=1))
            inventory.append(descriptor)
        hours,days=daily_provider(selected,inventory,day,day+timedelta(days=1),policies['daily']);hourly+=hours;daily+=days
    upsert(spark,'aqi_hourly',hourly);upsert(spark,'aqi_daily',daily)
    quarantine=[dict(observation_id=r['observation_id'],series_id=r['series_id'],time_start_utc=str(r['time_start_utc']),reason=r['missing_reason']) for r in canonical if r['quality_status']=='conflict']
    points=[dict(location_id=r['location_id'],latitude=r['latitude'],longitude=r['longitude'],province_id=r['province_id'],mapping_status=r['mapping_status']) for r in locations.values() if json.loads(r['metadata_json']).get('identity_contract')]
    return {'verified_runs':len(seen_runs),'selected_hours':len(hourly),'component_hour_rows':len(component_hours),'daily_rows':len(daily),'quarantined_identities':len(quarantine),'quarantined_observations':quarantine,'affected_dates':[str(d) for d in sorted(affected)],'source_manifest_hashes':input_hashes,'location_migration':plan,'sampling_points':points,'unmapped_sampling_points':[r['location_id'] for r in points if r['province_id'] is None],'location_identity_contract':'provider-request-point-v1' if points else None}


def ingest(spark,root,batch,start,end,policies,source_filter='all'):
    prepared=prepare(spark,root,batch,start,end,policies,source_filter)
    if 'availability' in prepared:return prepared
    return materialize(spark,prepared,batch,start,end,policies)
