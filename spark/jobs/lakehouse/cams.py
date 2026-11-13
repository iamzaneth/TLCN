"""Bounded original-GRIB -> immutable Bronze slices -> ordered Silver cubes.

Uses the verified EAC4 L60 physics, alignment and AQI model functions directly;
no previous Silver/Gold tables are read.
"""
from contextlib import ExitStack
from datetime import datetime,timedelta,timezone
from pathlib import Path
import tempfile
import json
import math
import sys
from core import HERE,identity,encoded,upsert,rows,table,checksum
from sources import bronze,series_row,UTC,VN
from physics import normalize_fields,CONTRACTS
from grib import read_message,align_grid_messages,PARAM_TO_COLUMN
from spatial import weights,METHOD as SPATIAL_METHOD
from aqi.model import estimate,calculate,METHOD,PROFILE
from aqi.engine import local_day_bounds,HOUR


def annual_sources(root,start,end):
    """Select complete physical fields for only the UTC years in a bounded scope."""
    base=Path(root)/'CAMS/EAC4'
    if start is None or end is None or start>=end:
        raise ValueError('CAMS requires a nonempty date range')
    lo=local_day_bounds(start)[0]-11*HOUR
    hi=local_day_bounds(end)[0]
    years=range(lo.year,hi.year+1)
    groups={}
    for year in years:
        paths={field:base/field/f'{year}.grib' for field in CONTRACTS}
        present={field:path for field,path in paths.items() if path.is_file()}
        if present and len(present)!=len(CONTRACTS):
            raise ValueError(f'CAMS year {year} has {len(present)}/20 physical fields')
        if present:groups[year]=present
    if not groups:
        raise ValueError('No CAMS source files in requested window')
    if start.year not in groups:
        raise ValueError('No CAMS source files for requested start year')
    if set(groups)!=set(range(min(groups),max(groups)+1)):
        raise ValueError('CAMS source years have a gap in requested window')
    # A missing boundary year is valid only when the archive begins or ends
    # there; the decoded messages still must cover the requested dates.
    return groups


def model_lineage(components,overall,derived):
    """Retain component coverage and exact endpoint identities with the result."""
    messages=set()
    for component in components:
        at=component['window_start']
        while at<component['window_end']:
            messages.update(v for v in derived.get((at,component['pollutant']),{}).get('input_snapshot_ids',[]) if v is not None)
            at+=HOUR
    return dict(overall,components=components,input_message_ids=sorted(messages))


def stage_bronze(spark,root,batch,start,end):
    """Archive the selected annual source files without modifying Landing."""
    files=[]
    for year,group in annual_sources(root,start,end).items():
        for field,source in sorted(group.items()):
            file_id=bronze(spark,source,'CAMS/EAC4',batch,{'original_archive':str(source),'kind':'original_grib_archive'})
            record=next(r for r in reversed(spark._lakehouse_input_files) if r['file_id']==file_id)
            files.append(dict(name=f'{field}/{year}.grib',file_id=file_id,uri=record['bronze_uri'],sha256=record['sha256'],bytes=record['bytes']))
    return dict(slices=files,selected_grib_bytes=sum(r['bytes'] for r in files))


def ingest(spark,root,batch,start,end,bronze_slices=None):
    groups=annual_sources(root,start,end)
    if bronze_slices is not None:
        expected={f'{field}/{year}.grib' for year in groups for field in CONTRACTS}
        if {r['name'] for r in bronze_slices}!=expected or len(bronze_slices)!=len(expected):
            raise ValueError('Invalid CAMS annual Bronze inventory')
    results=[]
    for year,group in groups.items():
        selected=[r for r in bronze_slices if r['name'].endswith(f'/{year}.grib')] if bronze_slices is not None else None
        results.append(_ingest_year(spark,root,batch,start,end,group,selected))
    grids={r['grid_id'] for r in results if r['grid_id'] is not None}
    if len(grids)!=1 or not sum(r['cube_times'] for r in results):
        raise ValueError('No aligned CAMS messages in requested window')
    return dict(cube_times=sum(r['cube_times'] for r in results),grid_id=grids.pop(),
        raw_lower_utc=results[0]['raw_lower_utc'],raw_upper_inclusive_utc=results[0]['raw_upper_inclusive_utc'],
        logical_archive_bytes_scanned=sum(r['logical_archive_bytes_scanned'] for r in results),
        selected_grib_bytes=sum(r['selected_grib_bytes'] for r in results),
        grib_messages_processed=sum(r['grib_messages_processed'] for r in results))


def _ingest_year(spark,root,batch,start,end,annual_files,bronze_slices):
    import eccodes as ec
    lo=local_day_bounds(start)[0]-11*HOUR;hi=local_day_bounds(end)[0]
    grid_coordinates={};aligned={};seen=set();files={};cube=[];grids=[];count=0;scanned_bytes=0;selected_bytes=0
    with tempfile.TemporaryDirectory(prefix='tlcn-grib-') as tmp,ExitStack() as stack:
        if bronze_slices is None:
            selected_inputs=[];pending=[]
            for field,source in sorted(annual_files.items()):
                selected=Path(tmp)/(field+'.grib')
                with source.open('rb') as f,selected.open('wb') as out:
                    while True:
                        handle=ec.codes_grib_new_from_file(f)
                        if handle is None:break
                        try:
                            t=datetime.strptime(str(ec.codes_get(handle,'validityDate'))+str(ec.codes_get(handle,'validityTime')).zfill(4),'%Y%m%d%H%M').replace(tzinfo=UTC)
                            if t>hi:break
                            if t>=lo:out.write(ec.codes_get_message(handle))
                        finally:ec.codes_release(handle)
                    scanned_bytes+=f.tell()
                selected_bytes+=selected.stat().st_size
                pending.append((field,source,selected))
            if not selected_bytes:
                return dict(cube_times=0,grid_id=None,raw_lower_utc=lo,raw_upper_inclusive_utc=hi,
                    logical_archive_bytes_scanned=scanned_bytes,selected_grib_bytes=0,grib_messages_processed=0)
            if any(not selected.stat().st_size for _,_,selected in pending):
                raise ValueError('CAMS annual fields have different coverage')
            for field,source,selected in pending:
                file_id=bronze(spark,selected,'CAMS/EAC4',batch,{'original_archive':str(source),'selected_start':lo,'selected_end_inclusive':hi,'kind':'unaltered_grib_messages'})
                selected_inputs.append((field,selected,file_id))
        else:
            if len(bronze_slices)!=len(CONTRACTS) or len({r['name'] for r in bronze_slices})!=len(CONTRACTS):raise ValueError('Invalid CAMS Bronze slice inventory')
            selected_inputs=[]
            for record in bronze_slices:
                name=record['name']
                if len(Path(name).parts)!=2 or Path(name).parts[0] not in CONTRACTS or not record['uri'].startswith('s3a://lakehouse/bronze/cams/eac4/'):
                    raise ValueError('Invalid CAMS Bronze slice path')
                selected=Path(tmp)/(Path(name).parts[0]+'.grib')
                jpath=spark._jvm.org.apache.hadoop.fs.Path(record['uri'])
                fs=jpath.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
                fs.copyToLocalFile(False,jpath,spark._jvm.org.apache.hadoop.fs.Path(str(selected)),True)
                if selected.stat().st_size!=record['bytes'] or checksum(selected)!=record['sha256']:
                    raise ValueError('CAMS Bronze slice checksum mismatch')
                selected_bytes+=record['bytes']
                selected_inputs.append((Path(name).parts[0],selected,record['file_id']))
        for name,selected,file_id in selected_inputs:
            handle=stack.enter_context(selected.open('rb'));message=read_message(ec,handle,seen,name)
            column=PARAM_TO_COLUMN[int(message[0]['paramId'])]
            if column in files:raise ValueError('Duplicate CAMS physical field')
            files[column]=(handle,file_id,message)
        if set(files)!=set(CONTRACTS):raise ValueError('All 20 CAMS physical fields required')
        messages={k:v[2] for k,v in files.items()}
        while not all(m is None for m in messages.values()):
            if any(m is None for m in messages.values()):raise ValueError('CAMS field times differ')
            meta,t,raw_grid,coordinates=align_grid_messages(messages,grid_coordinates,aligned)
            if t>hi:break
            if t<lo:
                seen.update(m[2] for m in messages.values())
                messages={k:read_message(ec,v[0],seen,k) for k,v in files.items()}
                continue
            grid=identity('ordered-cams-grid',coordinates)
            if not grids:
                grids.append(dict(grid_id=grid,latitudes=coordinates[0],longitudes=coordinates[1],ni=int(meta['Ni']),nj=int(meta['Nj']),
                    di=float(meta['iDirectionIncrementInDegrees']),dj=float(meta['jDirectionIncrementInDegrees']),metadata_json=encoded(meta)))
            elif grids[0]['grid_id']!=grid:raise ValueError('Horizontal grid changed inside bounded chunk')
            normalized=normalize_fields(messages)
            for metric,values in normalized.items():
                cube.append(dict(grid_id=grid,valid_time_utc=t,metric=metric,values=values,unit=CONTRACTS[metric][2],
                    vertical_support='model_level_60' if metric in ('co','no2','so2','o3','t_model','q_model') else 'model_surface',
                    source_file_id=files[metric][1],batch_id=batch,conversion_json=encoded({'contract':'EAC4-L60-SI-v1','metadata':messages[metric][0]})))
            count+=1
            if len(cube)>=2400:upsert(spark,'cams_cube',cube);cube=[]
            seen.update(m[2] for m in messages.values())
            messages={k:read_message(ec,v[0],seen,k) for k,v in files.items()}
        upsert(spark,'cams_cube',cube);upsert(spark,'cams_grid',grids)
    return {'cube_times':count,'grid_id':grids[0]['grid_id'] if grids else None,'raw_lower_utc':lo,'raw_upper_inclusive_utc':hi,
        'logical_archive_bytes_scanned':scanned_bytes,'selected_grib_bytes':selected_bytes,'grib_messages_processed':count*len(CONTRACTS)}


def spatial_cache(spark,grid):
    from shapely import wkb
    from shapely.ops import unary_union
    grouped={}
    for r in rows(spark,'geography'):grouped.setdefault((r['geography_id'],r['province_id']),[]).append(r)
    if len(grouped)!=34:raise ValueError('CAMS requires 34 verified province boundaries')
    result={};cached={};pending=[]
    for r in rows(spark,'spatial_weight'):cached.setdefault(r['cache_id'],[]).append(r)
    points=list(zip(range(len(grid['latitudes'])),grid['latitudes'],grid['longitudes']))
    for (geography,province),components in grouped.items():
        cache_id=identity(grid['grid_id'],geography,sorted(r['boundary_sha256'] for r in components),SPATIAL_METHOD)
        if cache_id in cached:result[province]=sorted(cached[cache_id],key=lambda r:r['point_index']);continue
        geom=unary_union([wkb.loads(bytes(r['boundary_wkb'])) for r in components])
        records=[dict(cache_id=cache_id,grid_id=grid['grid_id'],geography_id=geography,province_id=province,
            point_index=index,weight=weight,algorithm_version=SPATIAL_METHOD) for index,_,_,weight in weights(geom,points,grid['di'],grid['dj'])]
        if not records:raise ValueError('Province has no source grid intersection '+province)
        pending.extend(records);result[province]=sorted(records,key=lambda r:r['point_index'])
    upsert(spark,'spatial_weight',pending)
    return result


def compute(spark,start,end,policies,cube_snapshot=None,grid_snapshot=None):
    from pyspark.sql import functions as F
    lo=local_day_bounds(start)[0];hi=local_day_bounds(end)[0]
    grids=([r.asDict(recursive=True) for r in spark.read.option('snapshot-id',str(grid_snapshot)).table(table('cams_grid')).collect()]
           if grid_snapshot is not None else rows(spark,'cams_grid'))
    if len(grids)!=1:raise ValueError('Bounded CAMS currently requires one ordered horizontal grid')
    grid=grids[0];cache=spatial_cache(spark,grid)
    cube=(spark.read.option('snapshot-id',str(cube_snapshot)).table(table('cams_cube'))
          if cube_snapshot is not None else spark.table(table('cams_cube')))
    data=[r.asDict(recursive=True) for r in cube.where(
        (F.col('valid_time_utc')>=F.lit(lo-11*HOUR))&(F.col('valid_time_utc')<=F.lit(hi))).limit(18001).collect()]
    if len(data)>18000:raise ValueError('CAMS compute scope exceeds 31-day budget')
    from sources import instant
    endpoints={};series=[];metric_rows=[];hourly=[];daily=[]
    metric_names={'pm2p5':'pm25','pm10':'pm10','co':'co','no2':'no2','so2':'so2','o3':'o3'}
    for province,weight in cache.items():
        s=series_row('CAMS/EAC4','cams',province,'province',METHOD,'model_estimated','province_area','estimated_hourly_mean',PROFILE)
        series.append(s);sid=s['series_id'];inputs={};derived={}
        coverage=math.fsum(w['weight'] for w in weight)
        for row in data:
            at=instant(row['valid_time_utc']);metric=metric_names.get(row['metric'],row['metric'])
            total=math.fsum(float(row['values'][w['point_index']])*w['weight'] for w in weight)
            value=total/coverage if coverage>=policies['cams']['minimum_spatial_coverage'] else None
            if metric in metric_names.values():
                inputs[at,metric]=dict(hour_start_utc=at,value=value,pollutant=metric,metric_id=metric,series_id=sid,
                    source_dataset='CAMS/EAC4',source_version='EAC4-original-v2',unit=row['unit'],vertical_support=row['vertical_support'],
                    spatial_representation='province_area',source_resolution_minutes=60,analysis_semantics='EAC4_reanalysis',
                    temporal_support='instantaneous',quality_status='ok' if value is not None else 'insufficient_spatial_coverage',
                    # Logical endpoint identity is independent of chunk slice
                    # file IDs, but includes the complete decoded field and
                    # conversion metadata. Bronze remains linked by file ID.
                    input_snapshot_id=identity('cams-normalized-message',grid['grid_id'],at,row['metric'],row['values'],row['conversion_json']),spatial_coverage_ratio=coverage)
            if lo<=at<hi:
                metric_rows.append(dict(series_id=sid,metric=metric,granularity='hourly',period_start_utc=at,period_end_utc=at+HOUR,
                    value=value,unit=row['unit'],sum_value=value,valid_samples=1 if value is not None else 0,expected_samples=1,
                    minimum=value,maximum=value,quality_status='ok' if value is not None else 'missing',
                    aggregation_policy='instantaneous_model_value',lineage_json=encoded({'source_file_id':row['source_file_id'],'grid':grid['grid_id'],'spatial_coverage':coverage,
                        'wind_earth_relative':json.loads(row['conversion_json']).get('metadata',{}).get('uvRelativeToGrid')==0 if metric in ('u10','v10') else None})))
        at=lo-11*HOUR
        while at<hi:
            for metric in metric_names.values():
                r=estimate(at,inputs.get((at,metric)),inputs.get((at+HOUR,metric)),True)
                r.update(pollutant=metric,vertical_support='model_surface' if metric in ('pm25','pm10') else 'model_level_60')
                derived[at,metric]=r
            if at>=lo:
                components,overall=calculate('hourly',at,derived)
                overall=model_lineage(components,overall,derived)
                hourly.append(dict(series_id=sid,hour_start_utc=at,value=float(overall['aqi']) if overall['aqi'] is not None else None,
                    quality_status=overall['status'],missing_reason=overall['missing_reason'],policy_version=METHOD,lineage_json=encoded({'model':overall})))
            at+=HOUR
        day=start
        while day<end:
            components,overall=calculate('daily',day,derived)
            overall=model_lineage(components,overall,derived)
            value=float(overall['aqi']) if overall['aqi'] is not None else None
            daily.append(dict(series_id=sid,local_date=day,value=value,value_kind='model_daily_aqi',sum_hourly_aqi=None,
                valid_hours=None,expected_hours=None,coverage_ratio=coverage,coverage_kind='spatial_area',is_eligible=value is not None,
                quality_status=overall['status'],missing_reason=overall['missing_reason'],policy_version=METHOD,lineage_json=encoded(overall)))
            day+=timedelta(days=1)
    from atmosphere import wind_rows
    metric_rows+=wind_rows(metric_rows)
    upsert(spark,'series',series);upsert(spark,'aqi_hourly',hourly);upsert(spark,'aqi_daily',daily);upsert(spark,'metric_period',metric_rows)
    return {'model_hourly':len(hourly),'model_daily':len(daily),'metric_hourly':len(metric_rows),'eligible_model_days':sum(r['is_eligible'] for r in daily)}
