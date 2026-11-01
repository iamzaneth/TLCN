"""Explicit model method reads from canonical published scopes, never table heads."""
from app.repositories.gold.serving import literal,timestamp,instant
from app.repositories.gold.history import VN,daily_bounds

METHOD='cams-model-aqi-trapezoidal-v2'
METHODS={
    METHOD:dict(profile='cams_model_six_pollutants_v2',included=['pm25','pm10','co','no2','so2','o3'],excluded=[]),
}


def read(history,resolution,start,end,admin_code=None,timeline_id=None,limit=1000,compatibility_id=None,method_version=METHOD):
    if method_version not in METHODS:raise ValueError('Only six-pollutant CAMS model AQI v2 is supported')
    policy=METHODS[method_version]
    if resolution not in ('hourly','daily'):raise ValueError('Model AQI supports hourly/daily')
    context=history.resolve(timeline_id)
    segments,lower,upper,missing=history.select(context,start,end,source='cams',compatibility_id=compatibility_id)
    if resolution=='daily':daily_bounds(lower,upper)
    if (upper-lower).days>(366 if resolution=='daily' else 31):raise ValueError('Use daily resolution for long model AQI ranges')
    pieces=[];unavailable=[]
    name='fact_model_aqi_'+resolution
    timecol='hour_start_utc' if resolution=='hourly' else 'aqi_date_local'
    for s in segments:
        if s.get('withdrawn'):continue
        if name not in s['snapshots']:
            unavailable.append(dict(start=s['start'],end=s['end'],reason='model_method_not_materialized'));continue
        from app.repositories.gold.contracts import source_policy
        declared=source_policy(s.get('contract_sha256')).get('model_aqi_method')
        if declared and declared != method_version:
            unavailable.append(dict(start=s['start'],end=s['end'],reason='selected_release_uses_different_model_method'));continue
        lo,hi=max(lower,instant(s['start'])),min(upper,instant(s['end']))
        if resolution=='daily':daily_bounds(lo,hi)
        bound=lambda v:timestamp(v) if resolution=='hourly' else 'DATE '+literal(v.astimezone(VN).date())
        filters=['a.release_id='+literal(s['release_id']),'a.'+timecol+'>='+bound(lo),'a.'+timecol+'<'+bound(hi),
                 'a.method_version='+literal(method_version),'a.applicability_profile='+literal(policy['profile'])]
        if admin_code:filters.append('l.admin_code='+literal(admin_code))
        pieces.append('SELECT a.*,l.admin_code FROM '+history.serving.table(name,s)+' a JOIN '+
            history.serving.table('dim_air_quality_series',s)+' d ON d.release_id=a.release_id AND d.series_id=a.series_id JOIN '+
            history.serving.table('dim_location',s)+' l ON l.release_id=d.release_id AND l.location_id=d.location_id WHERE '+' AND '.join(filters))
    # Explicit diagnostic API retains its bounded response contract.
    if len(pieces)>32:raise ValueError('Model AQI scope exceeds scan budget; request smaller ranges')
    rows=history.client.query('SELECT * FROM ('+' UNION ALL '.join(pieces)+') m ORDER BY '+timecol+',series_id LIMIT '+str(limit+1)) if pieces else []
    if len(rows)>limit:raise ValueError('Model AQI response exceeds limit; narrow province/time scope')
    for r in rows:
        r.update(aqi_method_version=r.get('method_version'),source_system='cams',temporal_support='estimated_hourly_mean',
                 aqi_status=r.get('status'),derivation_method='cams-trapezoidal-hourly-mean-v1')
    return dict(published_timeline_id=context['timeline_id'],rows=rows,missing_scopes=missing+unavailable,
                label='Model-estimated AQI based on CAMS EAC4',method_version=method_version,
                applicability_profile=policy['profile'],included_pollutants=policy['included'],excluded_pollutants=policy['excluded'])


def enrich_dashboard(history, context, resolution, lower, upper, selection, rows):
    """Attach published model facts by release/series/time; never calculate AQI here."""
    if resolution not in ('hourly', 'daily') or not rows:
        return
    from app.repositories.gold.history_pages import batches, DATA_SCANS
    from app.repositories.base import DataSourceUnavailable
    segments, _, _, _ = history.select(context, lower, upper, **selection)
    timecol = 'hour_start_utc' if resolution == 'hourly' else 'aqi_date_local'
    def key(row):
        at = instant(row[timecol]) if resolution == 'hourly' else str(row[timecol])[:10]
        return row.get('release_id', row.get('published_release_id')), row['series_id'], at
    targets = {}
    for row in rows:
        if row.get('source') == 'cams':
            targets.setdefault(key(row), []).append(row)
    if not targets:
        return
    seen = set()
    name = 'fact_model_aqi_' + resolution
    for batch in batches(segments, DATA_SCANS):
        pieces = []
        for segment in batch:
            if name not in segment['snapshots']:
                continue
            if not any(v['source_system'] == 'cams' for v in segment['series']):
                continue
            from app.repositories.gold.contracts import source_policy
            declared = source_policy(segment.get('contract_sha256')).get('model_aqi_method')
            if declared and declared != METHOD:
                continue
            lo, hi = max(instant(lower), instant(segment['start'])), min(instant(upper), instant(segment['end']))
            bound = lambda at: timestamp(at) if resolution == 'hourly' else 'DATE ' + literal(at.astimezone(VN).date())
            filters = ['release_id=' + literal(segment['release_id']),
                       timecol + '>=' + bound(lo), timecol + '<' + bound(hi),
                       'method_version=' + literal(METHOD),
                       'applicability_profile=' + literal(METHODS[METHOD]['profile'])]
            series = sorted({k[1] for k in targets if k[0] == segment['release_id']})
            if not series:
                continue
            filters.append('series_id IN (' + ','.join(literal(s) for s in series) + ')')
            pieces.append('SELECT release_id,series_id,' + timecol +
                          ',aqi,category,status,missing_reason,aqi_origin,method_version,metadata_json FROM ' +
                          history.serving.table(name, segment) + ' WHERE ' + ' AND '.join(filters))
        facts = history.client.query(' UNION ALL '.join(pieces)) if pieces else []
        for fact in facts:
            identity = key(fact)
            if identity in seen:
                raise DataSourceUnavailable('Duplicate published model AQI for release/series/time')
            seen.add(identity)
            import json
            metadata = json.loads(fact.get('metadata_json') or '{}')
            for row in targets.get(identity, []):
                row.update(aqi=fact.get('aqi'), aqi_category=fact.get('category'),
                           aqi_status=fact.get('status'), aqi_missing_reason=fact.get('missing_reason'),
                           aqi_origin=fact.get('aqi_origin'), aqi_method_version=fact['method_version'],
                           dominant_pollutants=metadata.get('dominant_pollutants'))
