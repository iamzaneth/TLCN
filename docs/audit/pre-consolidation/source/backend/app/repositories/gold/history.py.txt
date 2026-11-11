"""Snapshot-pinned historical reads over an immutable, disjoint publication manifest."""
import base64
import calendar
from datetime import datetime,timedelta,time,timezone
import hashlib
import json
from app.repositories.base import DataSourceUnavailable
from app.repositories.gold.manifest import decode
from app.repositories.gold.history_pages import window,batches,DATA_SCANS
from app.repositories.gold.serving import instant,literal,timestamp

COLUMNS={'mart_air_quality_hourly': 'release_id,series_id,location_id,admin_code,source,source_resolution_minutes,temporal_support,spatial_representation,applicability_profile,pollutant,unit,value,quality_status,missing_reason,coverage,aqi,aqi_category,aqi_color,dominant_pollutants,aqi_method_version,aqi_status,aqi_missing_reason,aqi_origin,aqi_provider,provider_aqi_scheme,sub_index,provider_aqi,hour_start_utc,observation_time,grid_cells,effective_cells', 'mart_air_quality_daily': 'release_id,series_id,location_id,admin_code,source,source_resolution_minutes,temporal_support,spatial_representation,applicability_profile,pollutant,unit,value,quality_status,missing_reason,coverage,aqi,aqi_category,aqi_color,dominant_pollutants,aqi_method_version,aqi_status,aqi_missing_reason,aqi_origin,aqi_provider,provider_aqi_scheme,sub_index,provider_aqi,aqi_date_local,concentration_sum,valid_hours,expected_hours,missing_hours,completeness_ratio,minimum,maximum,aggregation_policy'}

VN=timezone(timedelta(hours=7))


def daily_bounds(lower,upper):
    if lower.astimezone(VN).time()!=time() or upper.astimezone(VN).time()!=time():
        raise ValueError('Daily/monthly bounds must align to VN midnight')


class GoldHistoryRepository:
    def __init__(self,serving):
        self.serving=serving
        self.client=serving.client
        self.prefix=serving.prefix

    def resolve(self,timeline_id=None,include_projection=True):
        table='gold_timeline' if timeline_id else 'gold_timeline_current'
        filters='channel='+literal(self.serving.channel)
        if timeline_id:filters+=' AND timeline_id='+literal(timeline_id)
        rows=self.client.query('SELECT timeline_id,manifest_json FROM '+self.prefix+table+' WHERE '+filters)
        if len(rows)!=1:raise DataSourceUnavailable('No unique published historical timeline; run the additive migration')
        result=rows[0].copy()
        try:
            manifest=decode(json.loads(result['manifest_json']))
            if manifest['version']!=1:raise ValueError('Unsupported timeline version')
            result['segments']=manifest['segments']
            for segment in result['segments']:
                if instant(segment['start'])>=instant(segment['end']):raise ValueError('Empty interval')
                if not segment.get('withdrawn'):
                    if not segment['snapshots'] or not all(type(v) is int and v>0 for v in segment['snapshots'].values()):raise ValueError('Invalid snapshots')
                    if not segment['release_id'] or not segment['method_version'] or not isinstance(segment['series'],list):raise ValueError('Missing semantic identity')
                    if any(not all(v.get(k) for k in ('series_id','source_system','applicability_profile')) for v in segment['series']):raise ValueError('Invalid series identity')
            lanes={s['compatibility_id'] for s in result['segments']}
            for lane in lanes:
                ordered=sorted((s for s in result['segments'] if s['compatibility_id']==lane),key=lambda s:s['start'])
                if any(instant(a['end'])>instant(b['start']) for a,b in zip(ordered,ordered[1:])):raise ValueError('Overlapping published segments')
        except (KeyError,TypeError,ValueError) as exc:raise DataSourceUnavailable('Invalid historical manifest') from exc
        from app.repositories.gold.projection import resolve as projection_snapshot
        result['_daily_serving_snapshot']=projection_snapshot(self,result) if include_projection else None
        return result

    def provider_station_catalog(self):
        """Resolve WAQI station labels from the same immutable published timeline."""
        context=self.resolve(include_projection=False)
        active=[s for s in context['segments'] if not s.get('withdrawn')]
        series={}
        for segment in active:
            for item in segment['series']:
                if item['source_system']=='waqi':
                    current=series.setdefault(item['series_id'],dict(start=segment['start'],end=segment['end']))
                    current['start']=min(current['start'],segment['start'])
                    current['end']=max(current['end'],segment['end'])
        if not series:
            return dict(published_timeline_id=context['timeline_id'],stations=[])
        latest=max(active,key=lambda s:s['end'])
        snapshots=latest['snapshots']
        if not all(name in snapshots for name in ('dim_air_quality_series','dim_location')):
            raise DataSourceUnavailable('Provider station dimensions are absent from the published timeline')
        series_table=self.prefix+'dim_air_quality_series FOR VERSION AS OF '+str(int(snapshots['dim_air_quality_series']))
        location_table=self.prefix+'dim_location FOR VERSION AS OF '+str(int(snapshots['dim_location']))
        rows=self.client.query(
            'SELECT DISTINCT s.series_id,s.location_id,l.name station_name '
            'FROM '+series_table+' s JOIN '+location_table+' l ON l.release_id=s.release_id AND l.location_id=s.location_id '
            "WHERE s.source_system='waqi' LIMIT 10000"
        )
        stations=[]
        for row in rows:
            bounds=series.get(row['series_id'])
            if bounds:
                stations.append(dict(series_id=row['series_id'],location_id=row['location_id'],
                    station_name=row['station_name'],start=bounds['start'][:10],end=bounds['end'][:10]))
        stations.sort(key=lambda row:(row['station_name'] or '').casefold())
        return dict(published_timeline_id=context['timeline_id'],stations=stations)

    def select(self,context,start=None,end=None,source=None,series_id=None,method_version=None,applicability_profile=None,compatibility_id=None):
        candidates=context['segments']
        if not candidates:raise DataSourceUnavailable('Empty historical timeline')
        matching=[s for s in candidates if (not s.get('withdrawn') or s.get('series'))
                  and (not compatibility_id or s['compatibility_id']==compatibility_id)
                  and (not method_version or s.get('method_version')==method_version)
                  and (not source or any(v['source_system']==source for v in s['series']))
                  and (not series_id or any(v['series_id']==series_id for v in s['series']))
                  and (not applicability_profile or any(v['applicability_profile']==applicability_profile for v in s['series']))]
        matching_lanes={s['compatibility_id'] for s in matching}
        scoped=matching+[s for s in candidates if s.get('withdrawn') and
                         (s['compatibility_id']==compatibility_id if compatibility_id else s['compatibility_id'] in matching_lanes)]
        bounds=scoped or candidates
        lower=instant(start) if start else min(instant(s['start']) for s in bounds)
        upper=instant(end) if end else max(instant(s['end']) for s in bounds)
        if lower>=upper:raise ValueError('End must follow start')
        selected=[]
        for s in candidates:
            if instant(s['start'])>=upper or instant(s['end'])<=lower:continue
            if compatibility_id and s['compatibility_id']!=compatibility_id:continue
            if not s.get('withdrawn') or s.get('series'):
                if method_version and s['method_version']!=method_version:continue
                if source and not any(v['source_system']==source for v in s['series']):continue
                if series_id and not any(v['series_id']==series_id for v in s['series']):continue
                if applicability_profile and not any(v['applicability_profile']==applicability_profile for v in s['series']):continue
            selected.append(s)
        lanes={s['compatibility_id'] for s in selected if not s.get('withdrawn')}
        if len(lanes)>1:raise ValueError('Incompatible historical policies; select source/series/method/profile/compatibility_id explicitly')
        if compatibility_id:lanes={compatibility_id}
        if lanes:selected=[s for s in selected if s['compatibility_id'] in lanes]
        missing=[];cursor=lower
        for s in sorted(selected,key=lambda s:s['start']):
            lo,hi=max(lower,instant(s['start'])),min(upper,instant(s['end']))
            if lo>cursor:missing.append(dict(start=cursor.isoformat(),end=lo.isoformat(),reason='unpublished_scope'))
            if s.get('withdrawn'):missing.append(dict(start=lo.isoformat(),end=hi.isoformat(),reason='withdrawn_scope'))
            cursor=max(cursor,hi)
        if cursor<upper:missing.append(dict(start=cursor.isoformat(),end=upper.isoformat(),reason='unpublished_scope'))
        return selected,lower,upper,missing

    def sql(self,segments,resolution,lower,upper,pollutant,admin_code,source,series_id,method_version=None,applicability_profile=None):
        table='mart_air_quality_hourly' if resolution=='hourly' else 'mart_air_quality_daily'
        timecol='hour_start_utc' if resolution=='hourly' else 'aqi_date_local'
        pieces=[]
        for s in segments:
            if s.get('withdrawn'):continue
            lo,hi=max(lower,instant(s['start'])),min(upper,instant(s['end']))
            if resolution!='hourly' and (lo.astimezone(VN).time()!=time() or hi.astimezone(VN).time()!=time()):raise ValueError('Daily/monthly scope must align to local VN midnight')
            filters=['release_id='+literal(s['release_id'])]
            if resolution=='hourly':filters += [timecol+'>='+timestamp(lo),timecol+'<'+timestamp(hi)]
            else:filters += [timecol+'>=DATE '+literal(lo.astimezone(VN).date()),timecol+'<DATE '+literal(hi.astimezone(VN).date())]
            for name,value in [('pollutant',pollutant),('admin_code',admin_code),('source',source),('series_id',series_id),('aqi_method_version',method_version),('applicability_profile',applicability_profile)]:
                if value:filters.append(name+'='+literal(value))
            pieces.append('SELECT '+COLUMNS[table]+' FROM '+self.serving.table(table,s)+' WHERE '+' AND '.join(filters))
        return ' UNION ALL '.join(pieces)

    def air_quality(self,resolution='hourly',start=None,end=None,pollutant='pm25',admin_code=None,source=None,
                    series_id=None,method_version=None,applicability_profile=None,compatibility_id=None,
                    timeline_id=None,limit=10000,cursor=None,context=None,_dashboard=False,_page=0):
        if resolution not in ('hourly','daily','monthly'):raise ValueError('Unknown resolution')
        limit=int(limit)
        if not 1<=limit<=25000:raise ValueError('Limit outside 1..25000')
        signature=hashlib.sha256(json.dumps([resolution,str(start),str(end),pollutant,admin_code,source,series_id,
            method_version,applicability_profile,compatibility_id],sort_keys=True).encode()).hexdigest()
        offset=0;page=_page;legacy=False;after=None;cursor_snapshot=None
        if cursor:
            try:
                token=json.loads(base64.urlsafe_b64decode(cursor.encode()).decode())
                if token['signature']!=signature or token['offset']<0:raise ValueError()
                if timeline_id and timeline_id!=token['timeline_id']:raise ValueError()
                timeline_id=token['timeline_id'];offset=int(token['offset'])
                legacy='version' not in token
                if not legacy and token['version'] not in (2,3):raise ValueError()
                after=token.get('after');cursor_snapshot=token.get('serving_snapshot')
                page=int(token.get('page',0))
                if page<0:raise ValueError()
            except Exception as exc:raise ValueError('Invalid cursor or changed filters') from exc
        if context and timeline_id and context['timeline_id']!=timeline_id:raise ValueError('Cursor and pinned context differ')
        context=context or self.resolve(timeline_id)
        segments,lower,upper,missing=self.select(context,start,end,source,series_id,method_version,applicability_profile,compatibility_id)
        if resolution!='hourly':daily_bounds(lower,upper)
        pinned=context.get('_daily_serving_snapshot') if resolution != 'hourly' else None
        if cursor and token.get('version') != 3:
            # Existing OFFSET cursors retain their canonical scope/page semantics.
            pinned=None
        if cursor_snapshot and cursor_snapshot != pinned:
            raise ValueError('Cursor serving snapshot is unavailable')
        if pinned:
            page_segments,page_lower,page_upper,next_page=segments,lower,upper,None
        elif legacy:
            if len([s for s in segments if not s.get('withdrawn')])>DATA_SCANS:raise ValueError('Restart pagination: legacy cursor exceeds bounded query scope')
            page_segments,page_lower,page_upper,next_page=segments,lower,upper,None
        else:
            page_segments,page_lower,page_upper,next_page=window(segments,resolution,lower,upper,page)
        if pinned:
            from app.repositories.gold.projection import sql as projection_sql
            sql=projection_sql(self,pinned,segments,lower,upper,pollutant,admin_code,source,series_id,method_version,applicability_profile)
        else:
            sql=self.sql(page_segments,resolution,page_lower,page_upper,pollutant,admin_code,source,series_id,method_version,applicability_profile)
        timecol='hour_start_utc' if resolution=='hourly' else 'aqi_date_local'
        if resolution=='monthly':
            timecol='month_local'
            # Daily sufficient statistics are canonical after scope overlay. No mean of means, no AVG(AQI).
            sql=('SELECT series_id,location_id,admin_code,source,pollutant,unit,aqi_method_version,applicability_profile,'
                 "CAST(date_trunc('month',aqi_date_local) AS date) month_local,"
                 'sum(concentration_sum)/nullif(sum(valid_hours),0) value,sum(concentration_sum) concentration_sum,'
                 'sum(valid_hours) valid_hours,sum(expected_hours) published_expected_hours,'
                 'count_if(valid_hours=expected_hours) valid_days,count_if(valid_hours>0) observed_days,count_if(aqi IS NOT NULL) aqi_valid_days,'
                 'min(minimum) minimum,max(maximum) maximum,'
                 "histogram(aqi_category) FILTER (WHERE aqi_category IS NOT NULL) aqi_category_counts "
                 'FROM ('+sql+') d GROUP BY series_id,location_id,admin_code,source,pollutant,unit,aqi_method_version,applicability_profile,date_trunc(\'month\',aqi_date_local)') if sql else ''
        projection='*'
        if _dashboard:
            projection='series_id,location_id,admin_code,source,pollutant,unit,aqi_method_version,applicability_profile,'+timecol+',value'
            if resolution=='monthly':projection+=',valid_hours'
            else:
                projection+=',release_id,source_resolution_minutes,temporal_support,spatial_representation,quality_status,missing_reason,coverage,aqi,aqi_category,aqi_status,aqi_missing_reason,aqi_origin,dominant_pollutants'
                projection+=',observation_time' if resolution=='hourly' else ',valid_hours'
        dashboard_filter=" WHERE pollutant IN ('pm25','pm10','co','no2','so2','o3')" if _dashboard else ''
        order=timecol+',series_id,pollutant'
        where=dashboard_filter
        if pinned:
            order+=',aqi_method_version,applicability_profile'
            if after:
                if not isinstance(after,list) or len(after)!=5:raise ValueError('Invalid keyset cursor')
                key_time='DATE '+literal(after[0])
                condition='('+order+') > ('+key_time+','+','.join(literal(v) for v in after[1:])+')'
                where+=(' AND ' if where else ' WHERE ')+condition
        rows=self.client.query('SELECT '+projection+' FROM ('+sql+') h'+where+' ORDER BY '+order+
            ('' if pinned else ' OFFSET '+str(offset))+' LIMIT '+str(limit+1)) if sql else []
        more=len(rows)>limit;rows=rows[:limit]
        for row in rows:
            row['published_release_id']=row.get('release_id')
            row['published_timeline_id']=context['timeline_id']
            row['resolution']=resolution
            row['calendar_timezone']='Asia/Ho_Chi_Minh'
            if resolution=='monthly':
                month=datetime.fromisoformat(str(row['month_local']))
                row['calendar_expected_hours']=calendar.monthrange(month.year,month.month)[1]*24
                row['expected_hours']=row['calendar_expected_hours']
                row['completeness_ratio']=row['valid_hours']/row['calendar_expected_hours']
                row['aqi']=None;row['aqi_origin']='not_defined_for_month'
                row['aggregation_policy']='sum(concentration_sum)/sum(valid_hours); daily categories per series-date-method; no monthly AQI'
            elif resolution=='daily':row['observation_time']=None
        token=dict(timeline_id=context['timeline_id'],signature=signature,offset=offset+limit if more else 0)
        if not legacy:token.update(version=2,page=page if more else next_page)
        if pinned:
            token.update(version=3,page=0,offset=0,serving_snapshot=pinned,
                         after=[str(rows[-1][k]) for k in (timecol,'series_id','pollutant','aqi_method_version','applicability_profile')] if more else None)
        next_cursor=base64.urlsafe_b64encode(json.dumps(token).encode()).decode() if more or next_page is not None else None
        return dict(published_timeline_id=context['timeline_id'],scope_start_utc=lower.isoformat(),scope_end_utc=upper.isoformat(),
                    compatibility_ids=sorted({s['compatibility_id'] for s in segments}),
                    published_release_ids=sorted({s['release_id'] for s in segments if not s.get('withdrawn')}),
                    missing_scopes=missing,resolution=resolution,next_cursor=next_cursor,rows=rows)

    def aqi_distribution(self,start=None,end=None,admin_code=None,source=None,series_id=None,
                         method_version=None,applicability_profile=None,compatibility_id=None,timeline_id=None,limit=25000):
        from app.repositories.gold.model_aqi import METHODS, read as read_model
        if method_version in METHODS:
            if source and source != 'cams':raise ValueError('Model AQI requires CAMS source')
            result=read_model(self,'daily',start,end,admin_code,timeline_id,limit,compatibility_id,method_version)
            counts={}
            for row in result['rows']:
                if series_id and row['series_id']!=series_id:continue
                category=row.get('category') or 'unavailable'
                counts[category]=counts.get(category,0)+1
            return dict(published_timeline_id=result['published_timeline_id'],counts=counts,
                        series_days=sum(counts.values()),missing_scopes=result['missing_scopes'],method_version=method_version)
        context=self.resolve(timeline_id,include_projection=False)
        segments,lower,upper,missing=self.select(context,start,end,source,series_id,method_version,applicability_profile,compatibility_id)
        daily_bounds(lower,upper)
        counts={}
        for batch in batches(segments):
            sql=self.sql(batch,'daily',lower,upper,'pm25',admin_code,source,series_id,method_version,applicability_profile)
            rows=self.client.query("SELECT coalesce(aqi_category,'unavailable') category,count(*) n FROM ("+sql+") d GROUP BY aqi_category")
            for row in rows:counts[row['category']]=counts.get(row['category'],0)+row['n']
        return dict(published_timeline_id=context['timeline_id'],counts=counts,series_days=sum(counts.values()),missing_scopes=missing)

    def quality(self,start=None,end=None,source=None,compatibility_id=None,timeline_id=None):
        context=self.resolve(timeline_id,include_projection=False)
        segments,lower,upper,missing=self.select(context,start,end,source=source,compatibility_id=compatibility_id)
        daily_bounds(lower,upper)
        grouped={}
        summed=('valid_measurements','expected_hours','observed_slots','missing_hours','invalid_measurements','collection_attempts','failed_ingestions')
        for batch in batches(segments):
            pieces=[]
            for s in batch:
                lo,hi=max(lower,instant(s['start'])),min(upper,instant(s['end']))
                daily_bounds(lo,hi)
                filters=['release_id='+literal(s['release_id']),'date_local>=DATE '+literal(lo.astimezone(VN).date()),'date_local<DATE '+literal(hi.astimezone(VN).date())]
                if source:filters.append('source='+literal(source))
                pieces.append('SELECT source,pollutant,valid_measurements,expected_hours,observed_slots,missing_hours,invalid_measurements,collection_attempts,failed_ingestions,latest_observation_time FROM '+self.serving.table('mart_source_quality_daily',s)+' WHERE '+' AND '.join(filters))
            sql=' UNION ALL '.join(pieces)
            rows=self.client.query('SELECT source,pollutant,'+','.join('sum('+name+') '+name for name in summed)+
                ',max(latest_observation_time) latest_observation_time FROM ('+sql+') q GROUP BY source,pollutant')
            for row in rows:
                key=(row['source'],row['pollutant'])
                if key not in grouped:grouped[key]=row.copy();continue
                current=grouped[key]
                for name in summed:
                    values=[v for v in (current[name],row[name]) if v is not None]
                    current[name]=sum(values) if values else None
                values=[v for v in (current['latest_observation_time'],row['latest_observation_time']) if v is not None]
                current['latest_observation_time']=max(values) if values else None
        rows=[grouped[k] for k in sorted(grouped)]
        for row in rows:
            row['absent_slots']=row['expected_hours']-row['observed_slots']
            row['missing_value_slots']=row['observed_slots']-row['valid_measurements']-row['invalid_measurements']
        return dict(published_timeline_id=context['timeline_id'],rows=rows,missing_scopes=missing,
                    note='Coverage in published series-days. missing_hours includes all unusable slots; absent_slots, missing_value_slots and invalid_measurements are separate. Collection telemetry remains NULL when unknown.')
