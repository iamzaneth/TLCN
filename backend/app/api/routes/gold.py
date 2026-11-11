"""Stable Dashboard endpoints backed by the single dimensional Gold repository."""
from datetime import datetime,date
from typing import Annotated,Literal
from fastapi import APIRouter,Request,Query,HTTPException,Depends
from app.api.auth import require_admin
from app.repositories.history_presentation import HistoryPresentation

router=APIRouter(prefix='/gold',tags=['gold'])
def repository(request):return HistoryPresentation(request.app.state.gold_repository.client)
def checked(function,*args,**kwargs):
    try:return function(*args,**kwargs)
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc

@router.get('/history/catalog')
def catalog(request:Request):return checked(repository(request).catalog)
@router.get('/provider/history/catalog')
def provider_catalog(request:Request):return checked(repository(request).catalog,provider=True)
@router.get('/provider/history/stations')
def provider_stations(request:Request):return checked(repository(request).catalog,provider=True)
@router.get('/native/waqi/stations')
def native_stations(request:Request):return checked(repository(request).catalog,native=True)

@router.get('/native/waqi/stations/{station_id}/history')
def native_history(request:Request,station_id:str,pollutant:str='aqi',start:date|None=None,end:date|None=None,limit:Annotated[int,Query(ge=1,le=25000)]=10000,release_id:str|None=None):
    exclusive=end.fromordinal(end.toordinal()+1) if end else None
    return checked(repository(request).read,'daily',start,exclusive,pollutant,series_id=station_id,timeline_id=release_id,limit=limit,native=True)

@router.get('/history')
@router.get('/air-quality')
def history(request:Request,resolution:Literal['hourly','daily','monthly','yearly']='hourly',start:datetime|None=None,end:datetime|None=None,pollutant:str='pm25',admin_code:str|None=None,source:str|None='cams',series_id:str|None=None,method_version:str|None=None,timeline_id:str|None=None,release_id:str|None=None,cursor:str|None=None,limit:Annotated[int,Query(ge=1,le=25000)]=10000,applicability_profile:str|None=None,compatibility_id:str|None=None):
    return checked(repository(request).read,resolution,start,end,pollutant,admin_code,source,series_id,method_version,timeline_id or release_id,cursor,limit,applicability_profile=applicability_profile,compatibility_id=compatibility_id)

@router.get('/provider/history')
def provider_history(request:Request,resolution:Literal['hourly','daily','monthly','yearly']='hourly',start:datetime|None=None,end:datetime|None=None,pollutant:str='pm25',admin_code:str|None=None,source:str|None=None,series_id:str|None=None,method_version:str|None=None,timeline_id:str|None=None,cursor:str|None=None,limit:Annotated[int,Query(ge=1,le=1000)]=250,applicability_profile:str|None=None,compatibility_id:str|None=None):
    return checked(repository(request).read,resolution,start,end,pollutant,admin_code,source,series_id,method_version,timeline_id,cursor,limit,provider=True,applicability_profile=applicability_profile,compatibility_id=compatibility_id)

@router.get('/model-aqi')
def model_aqi(request:Request,start:datetime,end:datetime,resolution:Literal['hourly','daily']='daily',admin_code:str|None=None,timeline_id:str|None=None,method_version:str|None=None,limit:Annotated[int,Query(ge=1,le=25000)]=1000):
    return checked(repository(request).read,resolution,start,end,'aqi',admin_code,'cams',method_version=method_version,timeline_id=timeline_id,limit=limit)

@router.get('/provinces/{admin_code}/aqi-calendar')
def calendar(request:Request,admin_code:str,months:Annotated[int,Query(ge=1,le=12)]=12,end:date|None=None,source:str='cams',series_id:str|None=None,method_version:str|None=None,timeline_id:str|None=None):
    return checked(repository(request).calendar,admin_code,months,end,source,series_id,method_version,timeline_id)

@router.get('/source-quality')
@router.get('/history/quality')
def quality(request:Request,timeline_id:str|None=None,release_id:str|None=None,source:str|None=None,start:datetime|None=None,end:datetime|None=None,compatibility_id:str|None=None):
    selected=source or (compatibility_id if compatibility_id in ('cams','waqi','api_ninjas') else None)
    return checked(repository(request).quality,timeline_id or release_id,selected,start,end)

@router.get('/history/aqi-distribution')
def distribution(request:Request,timeline_id:str|None=None,source:str|None=None,admin_code:str|None=None,method_version:str|None=None,start:datetime|None=None,end:datetime|None=None):
    return checked(repository(request).distribution,timeline_id=timeline_id,source=source,admin_code=admin_code,method_version=method_version,start=start,end=end)

@router.get('/environmental')
def environmental(request:Request,admin_code:str,release_id:str,at:datetime):
    h=repository(request).history;c=h.resolve(release_id)
    from app.repositories.sql import literal
    rows=h.client.query('SELECT f.metric,f.unit,m.metric_category physical_quantity,f.value,src.dataset_id,f.quality_status,f.temporal_support,CASE WHEN src.source_system=\'cams\' THEN CASE WHEN f.metric IN (\'t_model\',\'q_model\') THEN \'model_level_60\' ELSE \'model_surface\' END ELSE NULL END vertical_support FROM '+h.pinned(c,'fact_environmental_measurement')+' f JOIN '+h.pinned(c,'dim_metric')+' m ON f.metric_id=m.metric_id JOIN '+h.pinned(c,'dim_series')+' s ON f.series_id=s.series_id JOIN '+h.pinned(c,'dim_source')+' src ON s.source_id=src.source_id JOIN '+h.pinned(c,'dim_location')+' l ON s.location_id=l.location_id WHERE l.province_id='+literal(admin_code)+" AND f.granularity='hourly' AND f.period_start_utc=TIMESTAMP "+literal(at.astimezone(__import__('datetime').timezone.utc).strftime('%Y-%m-%d %H:%M:%S')+' UTC'))
    return dict(published_release_id=c['publication_id'],rows=rows)

@router.get('/map')
def province_map(request:Request,pollutant:str='pm25',at:datetime|None=None,release_id:str|None=None,source:str='cams',series_id:str|None=None,method_version:str|None=None):
    from datetime import timedelta,timezone
    from app.repositories.sql import literal
    from app.repositories.base import DataSourceUnavailable
    r=repository(request);h=r.history;c=h.resolve(release_id)
    if at is None:
        filters=["f.metric="+literal(pollutant),"f.granularity='hourly'",'s.source_system='+literal(source),"s.location_grain='province'"]
        if series_id:filters.append('s.series_id='+literal(series_id))
        if method_version:filters.append('s.method_version='+literal(method_version))
        rows=h.client.query('SELECT max(f.period_start_utc) at FROM '+h.pinned(c,'metric_period')+' f JOIN '+h.pinned(c,'series')+' s ON s.series_id=f.series_id WHERE '+' AND '.join(filters))
        if not rows or rows[0]['at'] is None:raise DataSourceUnavailable('No published province observations for map')
        at=datetime.fromisoformat(str(rows[0]['at']).replace('Z','+00:00'))
        if at.tzinfo is None:at=at.replace(tzinfo=timezone.utc)
    if at.tzinfo is None or at.minute or at.second or at.microsecond:raise HTTPException(422,'Map time must be an aligned hour with UTC offset')
    return checked(r.read,'hourly',at,at+timedelta(hours=1),pollutant,source=source,series_id=series_id,method_version=method_version,timeline_id=c['publication_id'],limit=25000)

@router.get('/admin/summary',dependencies=[Depends(require_admin)])
def admin_summary(request:Request,release_id:str|None=None):
    r=repository(request);c=r.history.resolve(release_id)
    h=r.history
    rows=h.client.query("SELECT s.source_system source,f.metric pollutant,f.unit,sum(f.sum_value)/nullif(sum(f.valid_samples),0) sample_mean,sum(f.valid_samples) valid_hour_samples,sum(f.expected_samples) expected_hour_samples,count_if(d.value IS NOT NULL) aqi_valid_series_days,count_if(json_extract_scalar(d.lineage_json,'$.category') IN ('unhealthy','very_unhealthy','hazardous')) unhealthy_series_days FROM "+h.pinned(c,'fact_pollutant_measurement')+' f JOIN '+h.pinned(c,'series')+' s ON s.series_id=f.series_id LEFT JOIN '+h.pinned(c,'aqi_daily')+" d ON d.series_id=f.series_id AND d.local_date=cast(f.period_start_utc AT TIME ZONE 'Asia/Ho_Chi_Minh' AS DATE) WHERE f.granularity='daily' AND f.unit_verification_status='verified_source_contract' GROUP BY s.source_system,f.metric,f.unit")
    return dict(published_release_id=c['publication_id'],calendar_timezone='Asia/Ho_Chi_Minh',aggregation_policy='valid-sample weighted; separate source/metric units',rows=rows)

@router.get('/native/emissions',dependencies=[Depends(require_admin)])
def native_emissions(request:Request,pollutant:str='co2',aggregation_level:Literal['totals','sectors','subsectors']='totals',period_type:Literal['year','month']='year',year:Annotated[int|None,Query(ge=1900,le=2200)]=None,source_type:Literal['point-source','gadm-aggregation']|None=None,limit:Annotated[int,Query(ge=1,le=5000)]=1000):
    h=repository(request).history;c=h.resolve()
    from app.repositories.sql import literal
    filters=['gas='+literal(pollutant),'aggregation_level='+literal('source' if source_type else aggregation_level)]
    if year is not None:filters.append('year(period_start)='+str(year))
    if source_type:filters.append('source_type='+literal(source_type))
    else:filters.append('date_diff(\'month\',period_start,period_end)'+('=1' if period_type=='month' else '=12'))
    rows=h.client.query('SELECT *,gas pollutant,quantity value FROM '+h.pinned(c,'emission')+' WHERE '+' AND '.join(filters)+' ORDER BY period_start,record_id LIMIT '+str(limit+1))
    if len(rows)>limit:raise HTTPException(422,'Narrow native emissions scope')
    return dict(published_release_id=c['publication_id'],quantity_kind='native_emission_quantity',rows=rows)
