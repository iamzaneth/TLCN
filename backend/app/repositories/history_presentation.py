"""Original frontend contracts, served exclusively from dimensional Gold pins."""
from datetime import date,datetime,time,timedelta,timezone
from app.repositories.history import HistoryRepository,VN
from app.repositories.sql import literal


def local_bound(value):
    if value is None:return None
    if isinstance(value,date) and not isinstance(value,datetime):return value.isoformat()
    instant=value if isinstance(value,datetime) else datetime.fromisoformat(str(value).replace('Z','+00:00'))
    return instant.astimezone(VN).date().isoformat() if instant.tzinfo else instant.date().isoformat()


class HistoryPresentation:
    def __init__(self,client):self.client=client;self.history=HistoryRepository(client)

    def catalog(self,provider=False,native=False,publication=None):
        h=self.history;c=h.resolve(publication)
        filters=" WHERE s.dataset_id='waqi/historical'" if native else " WHERE s.dataset_id IN ('waqi/live','api_ninjas/province_air_quality')" if provider else ''
        rows=self.client.query('SELECT s.*,l.name station_name,l.location_id,l.province_id,l.metadata_json,min(d.local_date) start,max(d.local_date) last_date,count(d.local_date) observed_days FROM '+h.pinned(c,'series')+' s JOIN '+h.pinned(c,'location')+' l ON s.location_id=l.location_id JOIN '+h.pinned(c,'aqi_daily')+' d ON d.series_id=s.series_id'+filters+' GROUP BY '+','.join('s.'+k for k in ['series_id','dataset_id','source_system','location_id','location_grain','method_version','aqi_origin','spatial_representation','temporal_support','applicability_profile','active_from','active_until'])+',l.name,l.location_id,l.province_id,l.metadata_json ORDER BY l.name')
        segments=[]
        for r in rows:
            r['start']=str(r['start']);r['end']=(date.fromisoformat(str(r['last_date']))+timedelta(days=1)).isoformat()
            r.update(station_id=r['series_id'],first_date=r['start'],location_label=r['station_name'],source_station_key=r['station_name'])
            import json
            metadata=json.loads(r.get('metadata_json') or '{}')
            if metadata.get('identity_contract')=='provider-request-point-v1':
                r.update(sampling_point_id=metadata['sampling_point_id'],request_coordinates={'latitude':metadata['request_latitude'],'longitude':metadata['request_longitude']},source_station_key=metadata['source_key'])
                r['location_label']=r['station_name']+' ('+metadata['request_latitude']+', '+metadata['request_longitude']+')'
            segments.append(dict(compatibility_id=r['series_id'],method_version=r['method_version'],start=r['start']+'T00:00:00+07:00',end=r['end']+'T00:00:00+07:00',series=[r],withdrawn=False))
        return dict(release_id=c['publication_id'],published_timeline_id=c['publication_id'],stations=rows,segments=segments,source_availability=c.get('source_availability',[]))

    def read(self,resolution='hourly',start=None,end=None,pollutant='pm25',admin_code=None,source=None,series_id=None,method_version=None,timeline_id=None,cursor=None,limit=1000,provider=False,native=False,applicability_profile=None,compatibility_id=None):
        if resolution!='hourly':
            for value in (start,end):
                if isinstance(value,datetime) or value is not None and 'T' in str(value):
                    parsed=value if isinstance(value,datetime) else datetime.fromisoformat(str(value).replace('Z','+00:00'))
                    if parsed.tzinfo is None or parsed.astimezone(VN).time()!=time():raise ValueError('Calendar bounds require Vietnam local midnight or date values')
        h=self.history
        fallback_prefix = f'overall.{pollutant}.'
        overall_cursor = cursor.removeprefix(fallback_prefix) if cursor and cursor.startswith(fallback_prefix) else None
        if overall_cursor is not None and (not provider or not overall_cursor):
            raise ValueError('Invalid provider cursor')
        c=h.resolve(timeline_id) if timeline_id or not cursor else None
        if compatibility_id and compatibility_id not in (source,series_id):raise ValueError('Selected compatibility does not match source/series')
        metric=('aqi' if pollutant=='aqi' else 'iaqi_'+pollutant) if native or provider else pollutant
        bound=lambda v:v.isoformat() if resolution=='hourly' and isinstance(v,datetime) else local_bound(v)
        options=dict(granularity=resolution,start=bound(start),end=bound(end),province_id=admin_code,source_system=source,series_id=series_id,method_version=method_version,publication_id=c['publication_id'] if c else None,limit=limit,cursor=cursor,applicability_profile=applicability_profile,dataset_ids=['waqi/historical'] if native else ['waqi/live','api_ninjas/province_air_quality'] if provider else None,context=c)
        values=h.history(metric='aqi' if overall_cursor else metric,
                         **(options | {'cursor': overall_cursor or cursor}))
        if c is None:
            c = h.resolve(values['publication_id'])
        overall = values
        component_missing = bool(overall_cursor) or (provider and metric != 'aqi' and not values['rows'] and not cursor)
        if metric != 'aqi' and not overall_cursor:
            base = options | {'cursor': None, 'publication_id': c['publication_id'], 'context': c}
            if values['rows']:
                rows = values['rows']
                first = rows[0]['period_start']
                last = rows[-1]['period_start']
                if resolution == 'hourly':
                    after = (datetime.fromisoformat(last.replace('Z', '+00:00')) + timedelta(hours=1)).isoformat()
                else:
                    first = local_bound(first)
                    after = (date.fromisoformat(local_bound(last)) + timedelta(days=1)).isoformat()
                # The published AQI join is only needed at timestamps on this
                # component page. Resolve it on the cursor's publication.
                overall = h.history(metric='aqi', **(base | {'start': first, 'end': after, 'limit': 25000}))
            elif component_missing:
                overall = h.history(metric='aqi', **base)
        lookup={(r['series_id'],str(r['period_start'])):r for r in overall['rows']}
        rows=[]
        # Overall rows anchor provider missing/component-absent states, without
        # copying overall six times into a stored fact.
        points=overall['rows'] if component_missing else values['rows']
        for r in points:
            at=str(r['period_start']);aqi=lookup.get((r['series_id'],at),r if metric=='aqi' else {})
            when=at if 'T' in at or ' ' in at else at+'T00:00:00+07:00'
            day=local_bound(when)
            observation_time=(aqi.get('observed_at_utc') if provider else when if resolution=='hourly' and not native else None)
            rows.append(dict(r,value=None if component_missing else r['value'],published_release_id=c['publication_id'],release_id=c['publication_id'],source=r['source_system'],admin_code=r.get('province_id'),observation_time=observation_time,hour_start_utc=when if resolution=='hourly' else None,aqi_date_local=day,observation_date=day,resolution=resolution,pollutant=pollutant,aqi=aqi.get('value'),provider_aqi=r['value'] if native else aqi.get('value') if provider else None,sub_index=r['value'] if metric!='aqi' and (native or provider) and not component_missing else None,aqi_origin=r['aqi_origin'],aqi_scheme='provider_native' if native or provider else 'model',provider_aqi_scheme='provider_reported',aqi_method_version=r['method_version'],coverage=r.get('coverage_ratio')))
        next_cursor = values['next_cursor']
        if component_missing:
            next_cursor = fallback_prefix + overall['next_cursor'] if overall['next_cursor'] else None
        return dict(published_release_id=c['publication_id'],release_id=c['publication_id'],published_timeline_id=c['publication_id'],published_release_ids=[c['publication_id']],resolution=resolution,rows=rows,next_cursor=next_cursor,missing_scopes=[],source_availability=c.get('source_availability',[]))

    def calendar(self,code,months=12,end=None,source='cams',series_id=None,method_version=None,timeline_id=None):
        h=self.history;c=h.resolve(timeline_id)
        if end is None:
            found=self.client.query('SELECT max(local_date) day FROM '+h.pinned(c,'aqi_daily'))
            end=date.fromisoformat(str(found[0]['day']))
        from app.repositories.calendar import calendar_window
        lo,hi=calendar_window(end,months)
        data=h.history(granularity='daily',start=str(lo),end=str(hi),province_id=code,source_system=source,series_id=series_id,method_version=method_version,publication_id=c['publication_id'],limit=25000,context=c)
        by_date={}
        for r in data['rows']:
            day=str(r['period_start'])[:10]
            if day in by_date:
                if source!='api_ninjas' or series_id:raise ValueError('Select one compatible series for the calendar')
                old=by_date[day]
                ids=sorted(set(old.get('sampling_point_series_ids',[old.get('series_id')]))|{r['series_id']})
                by_date[day]=dict(date=day,aqi=None,quality_status='ambiguous_sampling_points',missing_reason='multiple_provider_sampling_points_select_series',source=source,sampling_point_series_ids=ids,release_id=c['publication_id'])
                continue
            by_date[day]=dict(date=day,aqi=r['value'],quality_status=r['quality_status'],missing_reason=r.get('missing_reason'),source=r['source_system'],series_id=r['series_id'],method_version=r['method_version'],aqi_origin=r['aqi_origin'],release_id=c['publication_id'])
        rows=[];day=lo
        while day<hi:
            rows.append(by_date.get(str(day),dict(date=str(day),aqi=None,quality_status='unavailable',missing_reason='not_published')));day+=timedelta(days=1)
        return dict(start=str(lo),end=str(hi),months=months,published_timeline_id=c['publication_id'],valid_days=sum(r['aqi'] is not None for r in rows),rows=rows)

    def quality(self,timeline_id=None,source=None,start=None,end=None):
        h=self.history;c=h.resolve(timeline_id)
        filters=["f.granularity='hourly'"]
        if source:filters.append('s.source_system='+literal(source))
        if start:filters.append('f.period_start_utc>=TIMESTAMP '+literal(local_bound(start)+' 00:00:00 Asia/Ho_Chi_Minh'))
        if end:filters.append('f.period_start_utc<TIMESTAMP '+literal(local_bound(end)+' 00:00:00 Asia/Ho_Chi_Minh'))
        where=' WHERE '+' AND '.join(filters) if filters else ''
        result=self.client.query("SELECT s.source_system source,regexp_replace(f.metric,'^iaqi_','') pollutant,sum(f.valid_samples) valid_measurements,sum(f.expected_samples) expected_hours,sum(f.expected_samples-f.valid_samples) missing_hours,cast(NULL AS BIGINT) absent_slots,sum(CASE WHEN f.value IS NULL THEN 1 ELSE 0 END) missing_value_slots,sum(CASE WHEN f.quality_status IN ('invalid','conflict','invalid_input') THEN 1 ELSE 0 END) invalid_measurements,cast(NULL AS BIGINT) collection_attempts,cast(NULL AS BIGINT) failed_ingestions,max(f.period_start_utc) latest_observation_time FROM "+h.pinned(c,'metric_period')+' f JOIN '+h.pinned(c,'series')+" s ON f.series_id=s.series_id"+where+' GROUP BY s.source_system,f.metric')
        return dict(published_timeline_id=c['publication_id'],rows=result,coverage_basis='persisted_hourly_component_slots; absent slots remain unverified; overall reporting coverage is in fact_data_quality')

    def distribution(self,**options):
        h=self.history;c=h.resolve(options.get('timeline_id'));filters=['f.is_eligible']
        for field,key in [('l.province_id','admin_code'),('s.source_system','source'),('s.method_version','method_version')]:
            if options.get(key):filters.append(field+'='+literal(options[key]))
        if options.get('start'):filters.append('f.local_date>=DATE '+literal(local_bound(options['start'])))
        if options.get('end'):filters.append('f.local_date<DATE '+literal(local_bound(options['end'])))
        rows=self.client.query("SELECT coalesce(json_extract_scalar(f.lineage_json,'$.category'),'unavailable') category,count(*) n FROM "+h.pinned(c,'aqi_daily')+' f JOIN '+h.pinned(c,'series')+' s ON s.series_id=f.series_id JOIN '+h.pinned(c,'location')+' l ON l.location_id=s.location_id WHERE '+' AND '.join(filters)+' GROUP BY 1')
        return dict(published_timeline_id=c['publication_id'],counts={r['category']:r['n'] for r in rows},series_days=sum(r['n'] for r in rows))
