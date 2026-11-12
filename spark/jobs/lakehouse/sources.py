"""Original-source adapters for the AQ Lakehouse tables; never consume old Lakehouse facts."""
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
import csv
import json
import math
import tempfile
from core import identity,encoded,checksum,upsert,table,rows

VN=timezone(timedelta(hours=7));UTC=timezone.utc


def instant(value):
    if isinstance(value,datetime):return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    parsed=datetime.fromisoformat(str(value).replace('Z','+00:00'))
    if parsed.tzinfo is None:raise ValueError('Provider source clocks require an explicit UTC offset')
    return parsed.astimezone(UTC)

def number(value):
    if isinstance(value,bool):raise ValueError('Boolean is not a numeric source measurement')
    if isinstance(value,(int,float)) and not math.isfinite(float(value)):raise ValueError('Nonfinite source value')
    if value is None or str(value).strip().lower() in ('','na','n/a','nan','-'):return None
    value=float(value)
    if not math.isfinite(value):raise ValueError('Nonfinite source value')
    return value


from bronze import archive as bronze



# Frozen identity contract: changing the hash domain would replace every published key.
SERIES_ID_DOMAIN='v2-series'

def series_row(dataset,source,location,grain,method,origin,spatial,temporal,profile,active_from=None,active_until=None):
    return dict(series_id=identity(SERIES_ID_DOMAIN,dataset,location,method,profile),dataset_id=dataset,source_system=source,
        location_id=location,location_grain=grain,method_version=method,aqi_origin=origin,
        spatial_representation=spatial,temporal_support=temporal,applicability_profile=profile,
        active_from=active_from,active_until=active_until,metadata_json='{}')


def observation(series,metric,at,day,grain,value,unit,file_id,record,batch,**extra):
    return dict(observation_id=identity(series,metric,at,grain),series_id=series,metric=metric,
        time_start_utc=at,local_date=day,granularity=grain,observed_at_utc=extra.get('observed_at_utc'),
        scheduled_at_utc=extra.get('scheduled_at_utc'),collected_at_utc=extra.get('collected_at_utc'),
        value=value,unit=unit,native_value=extra.get('native_value',value),native_unit=extra.get('native_unit',unit),
        quality_status=extra.get('quality_status','ok' if value is not None else 'missing'),
        missing_reason=extra.get('missing_reason',None if value is not None else 'source_value_missing'),
        source_file_id=file_id,source_record=str(record),run_id=extra.get('run_id'),revision_id=identity(file_id,record,batch),
        lineage_json=encoded({'file_id':file_id,'record':record,'batch':batch}))


def geography(spark,root,batch):
    from shapely.geometry import shape
    dataset='reference/vietnamese-provinces-database'
    root=Path(root)/dataset/'json'
    metadata=json.loads((root/'vn_provinces_metadata.json').read_text())
    version=identity(metadata)
    metadata_file_id=bronze(spark,root/'vn_provinces_metadata.json',dataset,batch)
    hierarchy_file_id=bronze(spark,root/'full_json_generated_data_vn_units.json',dataset,batch)
    provinces=json.loads((root/'full_json_generated_data_vn_units.json').read_text())
    if len(provinces)!=34:raise ValueError('Expected 34 province identities')
    boundaries=[];locations=[]
    for province in provinces:
        code=province['Code'];name=province['Name']
        paths=list((root/'geojson').glob(code+'_*/*.geojson'))
        if len(paths)!=1:raise ValueError('Missing/ambiguous province geometry '+code)
        paths += [p for p in (root/'geojson').glob(code+'_*/*/*.geojson') if 'hoang_sa' in p.name or 'truong_sa' in p.name]
        for index,path in enumerate(paths):
            file_id=bronze(spark,path,dataset,batch)
            data=json.loads(path.read_text());features=data.get('features',[data])
            from shapely.ops import unary_union
            geom=unary_union([shape(f['geometry']) for f in features])
            if not geom.is_valid or geom.is_empty:raise ValueError('Invalid reference boundary '+str(path))
            boundaries.append(dict(geography_id=version,province_id=code,component_id=path.stem,name=name,
                component_kind='mainland' if index==0 else 'archipelago',boundary_wkb=bytes(geom.wkb),
                boundary_sha256=identity(geom.wkb.hex()),source_file_id=file_id))
        locations.append(dict(location_id=code,location_grain='province',name=name,province_id=code,
            latitude=None,longitude=None,mapping_status='verified',spatial_representation='province_area',metadata_json=encoded(dict(metadata,metadata_file_id=metadata_file_id,hierarchy_file_id=hierarchy_file_id))))
    if sum(r['component_kind']=='archipelago' for r in boundaries)!=2:raise ValueError('Both archipelago components required')
    previous=rows(spark,'geography')
    from dependencies import geographic_change
    change=geographic_change(previous,boundaries)
    if change['kind'] not in ('initial','unchanged'):
        if change['kind'] in ('province_identity','boundary_component','administrative_mapping'):
            raise ValueError('Unsupported geographic identity/mapping migration; no partial publication')
        from dependencies import require_complete_scope
        plan=getattr(spark,'_lakehouse_dependency_context',None)
        if not plan:raise ValueError('Geography changed: complete dependent rebuild required; partial geography activation is forbidden')
        if any(r['dataset_id'] in ('waqi/live','api_ninjas/province_air_quality') for r in rows(spark,'series')):
            raise ValueError('Geography change requires complete provider coordinate remapping; unsupported for retained provider history')
        require_complete_scope(plan['inputs'],'cams',plan['start'],plan['end'],plan['sources'],plan['enabled'])
    from core import frame,KEYS
    from incremental import reconcile
    reconcile(spark,table('geography'),frame(spark,'geography',boundaries),KEYS['geography'])
    upsert(spark,'location',locations)
    return {'provinces':len(locations),'components':len(boundaries),'geography_id':version,'dependency_change':change}


def waqi(spark,root,batch):
    dataset='waqi/historical';locations=[];series=[];total=0;overall_files=0
    for path in sorted((Path(root)/dataset).glob('*.csv')):
        file_id=bronze(spark,path,dataset,batch);loc=identity(dataset,path.name.casefold())
        locations.append(dict(location_id=loc,location_grain='station',name=path.stem,province_id=None,
            latitude=None,longitude=None,mapping_status='unverified',spatial_representation='station_point',metadata_json=encoded({'source_filename_label_only':True})))
        with path.open(encoding='utf-8-sig',newline='') as f:
            reader=csv.DictReader(line for line in f if not line.startswith('#'))
            obs=[];days=[];s=series_row(dataset,'waqi',loc,'station','waqi-native-unspecified-v1','provider_native','station_point','native_daily','station_reference')
            header=[c.strip().lower() for c in reader.fieldnames]
            if 'date' not in header or len(header)!=len(set(header)) or set(header)-{'date','aqi','pm25','pm10','o3','no2','so2','co'}:
                raise ValueError('Unverified WAQI native CSV column contract')
            has_overall='aqi' in header;overall_files+=has_overall
            for line,raw in enumerate(reader,2):
                if None in raw or any(value is None for value in raw.values()):raise ValueError('Inconsistent WAQI CSV row width')
                raw={k.strip().lower():v.strip() for k,v in raw.items() if k}
                if not raw.get('date'):continue
                y,m,d=map(int,raw['date'].replace('-','/').split('/'));day=date(y,m,d);days.append(day)
                at=datetime.combine(day,datetime.min.time(),VN).astimezone(UTC)
                for metric in header:
                    if metric=='date':continue
                    value=number(raw.get(metric))
                    if value is not None and value<0:raise ValueError('Negative provider IAQI')
                    obs.append(observation(s['series_id'],'aqi' if metric=='aqi' else 'iaqi_'+metric,at,day,'daily',value,'AQI',file_id,'csv:date='+day.isoformat(),batch))
                if not has_overall:
                    obs.append(observation(s['series_id'],'aqi',at,day,'daily',None,'AQI',file_id,'csv:date='+day.isoformat(),batch,missing_reason='overall_aqi_field_absent'))
            if not days:raise ValueError('Empty WAQI CSV '+str(path))
            s.update(active_from=min(days),active_until=max(days)+timedelta(days=1));series.append(s)
            # CSV is a complete source snapshot for this independent station series.
            from core import frame,KEYS
            from incremental import reconcile
            from pyspark.sql import functions as F
            reconcile(spark,table('observation'),frame(spark,'observation',obs),KEYS['observation'],F.col('series_id')==s['series_id'])
            total+=len(obs)
    upsert(spark,'location',locations);upsert(spark,'series',series)
    return {'stations':len(locations),'scalar_observations':total,'files_with_native_overall_aqi':overall_files}


def emission_period(row):
    """Resolve the source's annual or monthly period without losing data_month."""
    year=int(row['year'])
    month=int(row['month']) if row.get('month') else None
    reported=(row.get('data_month') or '').strip()
    if reported:
        import re
        if not re.fullmatch(r'\d{4}-\d{2}',reported):raise ValueError('Invalid emission data_month')
        reported_year,reported_month=map(int,reported.split('-'))
        if reported_year!=year or month is not None and month!=reported_month:
            raise ValueError('Conflicting emission period fields')
        month=reported_month
    if row.get('source_id') and month is not None:
        raise ValueError('Annual point-source emissions cannot declare a monthly period')
    lo=date(year,month or 1,1)
    if month is not None and not 1<=month<=12:raise ValueError('Invalid emission month')
    hi=(lo.replace(day=28)+timedelta(days=4)).replace(day=1) if month else date(year+1,1,1)
    return lo,hi


def emission_record_locator(row,lo,hi):
    """Use the same logical CSV record identity as the restored Silver parser."""
    if row.get('source_id'):
        return 'csv:source_id='+str(row['source_id'])+';year='+str(lo.year)+';gas='+row['gas']
    period=lo.strftime('%Y-%m') if hi!=date(lo.year+1,1,1) or lo.month!=1 else str(lo.year)
    return ('csv:country='+row['country']+';period='+period+';gas='+row['gas']+
        ';level='+row['aggregation']+';sector='+(row.get('sector') or '<TOTAL>')+
        ';subsector='+(row.get('subsector') or '<NONE>'))


def emissions(spark,root,batch):
    dataset='climate_trace/climate_trace_vietnam';output=[];keys={};duplicates=0
    for path in sorted((Path(root)/dataset).rglob('*.csv')):
        file_id=bronze(spark,path,dataset,batch)
        with path.open(encoding='utf-8-sig',newline='') as f:
            for line,row in enumerate(csv.DictReader(f),2):
                if row['country']!='VNM':raise ValueError('Unexpected emission country')
                year=int(row['year']);lo,hi=emission_period(row)
                source=row.get('source_id') or None;level='source' if source else row['aggregation']
                sector=row.get('sector') or None;subsector=row.get('subsector') or None
                key=identity(dataset,level,source,sector,subsector,row['gas'],lo,hi)
                value=number(row.get('emissionsQuantity',row.get('annual_emissions_quantity')))
                signature=(value,number(row.get('latitude')),number(row.get('longitude')),row.get('source_type') or None)
                if key in keys:
                    if keys[key]!=signature:raise ValueError('Conflicting emissions logical key')
                    duplicates+=1;continue
                keys[key]=signature
                # Signed net quantities include verified source 'removals' rows;
                # preserve their sign while keeping unknown units explicitly NULL.
                output.append(dict(record_id=key,dataset_id=dataset,aggregation_level=level,source_id=source,source_type=row.get('source_type'),
                    sector=row.get('sector') or None,subsector=row.get('subsector') or None,gas=row['gas'],period_start=lo,period_end=hi,
                    period_status='partial_year' if source and year==2026 else 'source_reported',quantity=value,unit=None,unit_status='unverified',
                    latitude=number(row.get('latitude')),longitude=number(row.get('longitude')),source_file_id=file_id,source_record=emission_record_locator(row,lo,hi),batch_id=batch))
    from core import frame,KEYS
    from incremental import reconcile
    from pyspark.sql import functions as F
    changes=reconcile(spark,table('emission'),frame(spark,'emission',output),KEYS['emission'],F.col('dataset_id')==dataset)
    return {'records':len(output),'changes':changes,'exact_duplicate_rows_skipped':duplicates,'unit_policy':'unknown_retained_null','aggregation_levels':sorted({r['aggregation_level'] for r in output})}
