"""Optional, exact-timeline projection. Missing migration uses canonical fallback."""
import json
from app.repositories.base import DataSourceUnavailable
from app.repositories.gold.serving import literal


def resolve(history, context):
    try:
        rows=history.client.query('SELECT snapshots_json FROM '+history.prefix+'gold_serving_manifest WHERE timeline_id='
                                 +literal(context['timeline_id'])+' AND channel='+literal(history.serving.channel))
    except DataSourceUnavailable as exc:
        # Only absent additive table may fall back; timeouts/corruption remain visible.
        if 'TABLE_NOT_FOUND' in str(exc):return None
        raise
    if not rows:return None
    if len(rows)!=1:raise DataSourceUnavailable('Duplicate serving manifest')
    try:
        snapshots=json.loads(rows[0]['snapshots_json'])
        value=snapshots['serve_air_quality_daily']
        if type(value) is not int or value<=0:raise ValueError()
        return value
    except (KeyError,TypeError,ValueError) as exc:raise DataSourceUnavailable('Invalid serving snapshot') from exc


def sql(history, pinned, segments, lower, upper, pollutant, admin_code, source, series_id, method, profile):
    from app.repositories.gold.history import VN
    lanes=sorted({s['compatibility_id'] for s in segments})
    if not lanes:return ''
    filters=['aqi_date_local>=DATE '+literal(lower.astimezone(VN).date()),
             'aqi_date_local<DATE '+literal(upper.astimezone(VN).date()),
             'compatibility_id IN ('+','.join(literal(v) for v in lanes)+')']
    for name,value in [('pollutant',pollutant),('admin_code',admin_code),('source',source),('series_id',series_id),
                       ('aqi_method_version',method),('applicability_profile',profile)]:
        if value:filters.append(name+'='+literal(value))
    from app.repositories.gold.history import COLUMNS
    return 'SELECT '+COLUMNS['mart_air_quality_daily']+' FROM '+history.prefix+'serve_air_quality_daily FOR VERSION AS OF '+str(pinned)+' WHERE '+' AND '.join(filters)
