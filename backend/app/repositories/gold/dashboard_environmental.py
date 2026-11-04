"""Read published environmental quantities alongside the AQI dashboard.

Only the same timeline's disjoint CAMS segments are used. Wide, bounded reads
avoid twelve separate metric requests. Nothing here computes or changes AQI.
"""
from datetime import date
from math import isfinite
from app.repositories.base import DataSourceUnavailable
from app.repositories.gold.history import VN, daily_bounds
from app.repositories.gold.serving import instant, literal, timestamp
from app.schemas.dashboard import DashboardTrendRecord, MetricMetadata

METRICS = {
    'pm1': ('ug/m3', 'µg/m³', 'mass_concentration'),
    **{key: ('mg/m2', 'mg/m²', 'column_mass') for key in ('o3_column', 'no2_column', 'so2_column', 'co_column')},
    'aod550': ('1', '1', 'optical_depth'),
    **{key: ('degC', '°C', 'temperature') for key in ('t2m', 'd2m')},
    **{key: ('hPa', 'hPa', 'pressure') for key in ('sp', 'mslp')},
    **{key: ('m/s', 'm/s', 'wind_component') for key in ('u10', 'v10')},
}
MAX_POINTS = 25000


def metric_key(metric):
    return DashboardTrendRecord.model_fields[metric].alias or metric


def point_time(value, resolution):
    if resolution == 'hourly':
        return instant(value)
    day = date.fromisoformat(str(value)[:10])
    return day.replace(day=1) if resolution == 'monthly' else day


def read_environmental_catalog(history, context, lower, upper, selection):
    """Discover quantities in a pinned publication, independently of query gaps.

    This is metadata only: values outside the requested period are never copied
    into its observations. One segment keeps discovery bounded on long timelines.
    """
    selected, _, _, _ = history.select(context, lower, upper, **selection)
    def eligible(segments):
        return [s for s in segments if not s.get('withdrawn') and
                any(v.get('source_system') == 'cams' for v in s.get('series', [])) and
                'dim_location' in s.get('snapshots', {}) and
                {'fact_environmental_hourly', 'mart_environmental_daily'} & set(s.get('snapshots', {}))]
    candidates = eligible(selected)
    if not candidates:
        available, _, _, _ = history.select(context, **selection)
        candidates = eligible(available)
    if not candidates:
        return {}, 'not_published'
    segment = max(candidates, key=lambda s: instant(s['end']))
    hourly = 'fact_environmental_hourly' in segment['snapshots']
    table = 'fact_environmental_hourly' if hourly else 'mart_environmental_daily'
    timecol = 'hour_start_utc' if hourly else 'period_start_local'
    lo, hi = instant(segment['start']), instant(segment['end'])
    if hourly:
        bounds = f'e.{timecol}>={timestamp(lo)} AND e.{timecol}<{timestamp(hi)}'
    else:
        daily_bounds(lo, hi)
        bounds = f'e.{timecol}>=DATE {literal(lo.astimezone(VN).date())} AND e.{timecol}<DATE {literal(hi.astimezone(VN).date())}'
    sql = ('SELECT e.metric,e.unit,e.physical_quantity,count(e.value) valid_values,'+
           'count(DISTINCT e.dataset_id) dataset_count FROM '+history.serving.table(table, segment)+
           ' e JOIN '+history.serving.table('dim_location', segment)+' l ON e.location_id=l.location_id AND '+
           history.serving.release_filter(segment, 'l')+" AND l.location_kind='province' WHERE "+
           history.serving.release_filter(segment, 'e')+' AND '+bounds+' AND e.metric IN ('+
           ','.join(literal(metric) for metric in METRICS)+
           ') GROUP BY e.metric,e.unit,e.physical_quantity LIMIT '+str(len(METRICS)+1))
    rows = history.client.query(sql)
    metadata, seen = {}, set()
    for row in rows:
        metric = row['metric']
        if metric not in METRICS or metric in seen or row['dataset_count'] != 1:
            raise DataSourceUnavailable('Ambiguous published environmental catalog')
        seen.add(metric)
        native_unit, display_unit, quantity = METRICS[metric]
        if row['unit'] != native_unit or row['physical_quantity'] != quantity:
            raise DataSourceUnavailable('Unverified published environmental catalog units')
        if row['valid_values'] > 0:
            metadata[metric_key(metric)] = MetricMetadata(unit=display_unit, quantity=quantity, quality_status='validated')
    return metadata, 'ready' if metadata else 'empty'


def read_environmental(history, context, resolution, lower, upper, selection):
    segments, _, _, _ = history.select(context, lower, upper, **selection)
    table = 'fact_environmental_hourly' if resolution == 'hourly' else 'mart_environmental_daily'
    timecol = 'hour_start_utc' if resolution == 'hourly' else 'period_start_local'
    pieces = []
    for segment in segments:
        if segment.get('withdrawn') or not any(s.get('source_system') == 'cams' for s in segment.get('series', [])):
            continue
        if not {table, 'dim_location'} <= set(segment.get('snapshots', {})):
            continue  # An older publication must not borrow current environmental data.
        lo, hi = max(instant(lower), instant(segment['start'])), min(instant(upper), instant(segment['end']))
        if lo >= hi:
            continue
        if resolution == 'hourly':
            bounds = f'e.{timecol}>={timestamp(lo)} AND e.{timecol}<{timestamp(hi)}'
        else:
            daily_bounds(lo, hi)
            bounds = f'e.{timecol}>=DATE {literal(lo.astimezone(VN).date())} AND e.{timecol}<DATE {literal(hi.astimezone(VN).date())}'
        fields = []
        for metric in METRICS:
            condition = f" FILTER (WHERE e.metric={literal(metric)})"
            fields += [f'max(e.value){condition} v_{metric}', f'max(e.unit){condition} u_{metric}',
                       f'max(e.physical_quantity){condition} q_{metric}', f'count(*){condition} r_{metric}']
            if resolution == 'hourly':
                fields += [f'count(e.value){condition} n_{metric}', f'sum(e.value){condition} s_{metric}']
            else:
                fields += [f'max(e.valid_samples){condition} n_{metric}', f'max(e.value_sum){condition} s_{metric}']
        pieces.append('SELECT l.admin_code,e.'+timecol+' environmental_time,count(DISTINCT e.dataset_id) dataset_count,'+
                      ','.join(fields)+' FROM '+history.serving.table(table, segment)+' e JOIN '+
                      history.serving.table('dim_location', segment)+' l ON e.location_id=l.location_id AND '+
                      history.serving.release_filter(segment, 'l')+" AND l.location_kind='province' WHERE "+
                      history.serving.release_filter(segment, 'e')+' AND '+bounds+' AND e.metric IN ('+
                      ','.join(literal(metric) for metric in METRICS)+') GROUP BY l.admin_code,e.'+timecol)
    points, metadata, seen = {}, {}, set()
    # Keep the same bounded snapshot scan budget as the historical reader.
    for start in range(0, len(pieces), 8):
        sql = 'SELECT * FROM ('+' UNION ALL '.join(pieces[start:start+8])+') environmental LIMIT '+str(MAX_POINTS+1)
        rows = history.client.query(sql)
        if len(rows) > MAX_POINTS:
            raise DataSourceUnavailable('Environmental dashboard scope exceeds rendering limit')
        for row in rows:
            if row['dataset_count'] != 1:
                raise DataSourceUnavailable('Ambiguous published environmental dataset')
            native_time = point_time(row['environmental_time'], 'hourly' if resolution == 'hourly' else 'daily')
            identity = (row['admin_code'], native_time)
            if identity in seen:
                raise DataSourceUnavailable('Overlapping environmental dashboard observations')
            seen.add(identity)
            if len(seen) > MAX_POINTS:
                raise DataSourceUnavailable('Environmental dashboard scope exceeds rendering limit')
            at = point_time(row['environmental_time'], resolution)
            values = points.setdefault((row['admin_code'], at), {})
            for metric, (native_unit, display_unit, quantity) in METRICS.items():
                records = int(row.get('r_'+metric) or 0)
                if not records:
                    continue
                if records != 1 or row['u_'+metric] != native_unit or row['q_'+metric] != quantity:
                    raise DataSourceUnavailable('Unverified environmental metric identity or units')
                count = int(row['n_'+metric] or 0)
                value, total = row['v_'+metric], row['s_'+metric]
                if count < 0 or count and (value is None or total is None or not isfinite(value) or not isfinite(total)):
                    raise DataSourceUnavailable('Invalid published environmental samples')
                metadata[metric_key(metric)] = MetricMetadata(unit=display_unit, quantity=quantity, quality_status='validated')
                if resolution == 'monthly':
                    old_sum, old_count = values.get(metric, (0., 0))
                    values[metric] = (old_sum + (total if count else 0.), old_count + count)
                else:
                    values[metric] = (value if count else None, count)
    if resolution == 'monthly':
        for values in points.values():
            for metric, (total, count) in values.items():
                values[metric] = (total/count if count else None, count)
    return points, metadata
