"""Calendar projection: published daily AQI, one compatible series per local day."""
from datetime import datetime, time, timedelta
from app.repositories.gold.history import VN
from app.repositories.base import DataSourceUnavailable


def calendar_window(anchor, months=12):
    last = anchor.replace(day=1)
    end = (last.replace(day=28) + timedelta(days=4)).replace(day=1)
    index = last.year * 12 + last.month - months
    start = last.replace(year=index // 12, month=index % 12 + 1)
    return start, end


def aqi_calendar(history, admin_code, months=12, end=None, timeline_id=None, **selection):
    from app.repositories.gold.model_aqi import METHODS
    requested=selection.get('method_version')
    if requested and requested.startswith('cams-model-aqi-') and requested not in METHODS:
        raise ValueError('Only six-pollutant CAMS model AQI v2 is supported')
    context = history.resolve(timeline_id)
    scope_selection=dict(selection)
    if scope_selection.get('method_version') in METHODS:scope_selection.pop('method_version')
    segments, _, upper, _ = history.select(context, **scope_selection)
    active = [s for s in segments if not s.get('withdrawn')]
    if not active:
        raise DataSourceUnavailable('No active published calendar scope')
    anchor = end or (upper - timedelta(microseconds=1)).astimezone(VN).date()
    lower, upper = calendar_window(anchor, months)
    start = datetime.combine(lower, time(), VN)
    stop = datetime.combine(upper, time(), VN)
    days = {}
    cursor = None
    from app.repositories.gold.model_aqi import METHODS, read as read_model
    model = selection.get('method_version') in METHODS
    for _ in range(64):
        if model:
            result = read_model(history,'daily',start,stop,admin_code,context['timeline_id'],1000,selection.get('compatibility_id'),method_version=selection['method_version'])
            result['next_cursor'] = None
            result['rows'] = [dict(r,aqi_category=r.get('category'),aqi_status=r.get('status'),
                aqi_missing_reason=r.get('missing_reason'),source='cams',aqi_method_version=r.get('method_version'),
                published_release_id=r.get('release_id')) for r in result['rows']]
        else:
            result = history.air_quality('daily', start, stop, 'pm25', admin_code,
                                    timeline_id=context['timeline_id'], limit=1000,
                                    cursor=cursor, context=context, **selection)
        for row in result['rows']:
            day = str(row['aqi_date_local'])[:10]
            if day in days:
                raise ValueError('Select one compatible series per province/day')
            days[day] = dict(date=day, aqi=row.get('aqi'), category=row.get('aqi_category'),
                quality_status=row.get('aqi_status'), missing_reason=row.get('aqi_missing_reason'),
                source=row.get('source'), series_id=row.get('series_id'), aqi_origin=row.get('aqi_origin'),
                method_version=row.get('aqi_method_version'), release_id=row.get('published_release_id'))
        cursor = result['next_cursor']
        if not cursor:
            break
    else:
        raise ValueError('Calendar exceeds bounded scan budget')
    date = lower
    rows = []
    while date < upper:
        rows.append(days.get(date.isoformat(), dict(date=date.isoformat(), aqi=None, category=None,
                    quality_status='missing', missing_reason='unpublished_or_absent_day')))
        date += timedelta(days=1)
    return dict(province_code=admin_code, start=lower, end=upper, months=months,
                calendar_timezone='Asia/Ho_Chi_Minh', published_timeline_id=context['timeline_id'],
                valid_days=sum(r['aqi'] is not None for r in rows), rows=rows)
