"""Dashboard-only calendar AQI averages; Gold facts remain unchanged."""
from collections import defaultdict
from datetime import datetime, time
from math import isfinite
from app.repositories.gold.history import VN
from app.repositories.gold.history_pages import next_month


def mean(values):
    valid = [v for v in values if isinstance(v, (int, float)) and isfinite(v)]
    return sum(valid) / len(valid) if valid else None


def enrich_monthly(history, context, lower, upper, selection, rows):
    from app.repositories.gold.dashboard_history import read_dashboard_history
    from app.repositories.gold.model_aqi import enrich_dashboard
    months = sorted({str(row['month_local'])[:7] for row in rows})
    for month in months:
        day = datetime.fromisoformat(month + '-01').date()
        lo = max(lower, datetime.combine(day, time(), VN))
        hi = min(upper, datetime.combine(next_month(day), time(), VN))
        daily = read_dashboard_history(history, context, 'daily', lo, hi, selection)['rows']
        enrich_dashboard(history, context, 'daily', lo, hi, selection, daily)
        values = defaultdict(dict)
        for row in daily:
            # Each pollutant repeats the overall AQI. Count a series-day once.
            key = (row['series_id'], row['aqi_method_version'], row['applicability_profile'])
            values[key][str(row['aqi_date_local'])[:10]] = row.get('aqi')
        for row in rows:
            if str(row['month_local'])[:7] != month:
                continue
            key = (row['series_id'], row['aqi_method_version'], row['applicability_profile'])
            # Model enrichment replaces method identity on daily records.
            if row['source'] == 'cams':
                from app.repositories.gold.model_aqi import METHOD
                key = (row['series_id'], METHOD, row['applicability_profile'])
            samples = list(values.get(key, {}).values())
            row.update(aqi=mean(samples), aqi_origin='daily_aqi_mean',
                       aqi_valid_days=sum(v is not None for v in samples),
                       aqi_method_version=key[1], aqi_category=None,
                       aqi_status='aggregated' if mean(samples) is not None else 'unavailable',
                       aqi_missing_reason=None if mean(samples) is not None else 'no_valid_daily_aqi')


def yearly_dashboard(data):
    """Equal weight per available month, never weight by number of days."""
    groups = defaultdict(list)
    for row in data.dashboard_trend_records:
        groups[(row.province_code, str(row.date)[:4])].append(row)
    records = []
    for (code, year), months in sorted(groups.items()):
        values = months[0].model_dump()
        values.update(province_code=code, date=year + '-01-01')
        for key, value in values.items():
            if key not in ('province_code', 'date', 'metric_sample_counts', 'metric_quality_reasons') and (value is None or isinstance(value, (int, float))):
                values[key] = mean([getattr(row, key) for row in months])
        values['metric_sample_counts'] = {'aqi': sum(row.aqi is not None for row in months)}
        records.append(type(months[0])(**values))
    data.dashboard_trend_records = records
    latest = max((row.date for row in records), default=None)
    by_code = {row.province_code: row for row in records if row.date == latest}
    for snapshot in data.province_snapshots:
        row = by_code.get(snapshot.province_code)
        for name in type(row).model_fields if row else ['aqi']:
            if name not in ('province_code', 'date', 'metric_sample_counts', 'metric_quality_reasons') and name in type(snapshot).model_fields:
                setattr(snapshot, name, getattr(row, name) if row else None)
        snapshot.status = None
        snapshot.aqi_origin = 'monthly_aqi_mean'
        snapshot.aqi_status = 'aggregated' if snapshot.aqi is not None else 'unavailable'
        snapshot.aqi_missing_reason = None if snapshot.aqi is not None else 'no_valid_monthly_aqi'
        snapshot.dominant_pollutants = None
        snapshot.observation_time = None
        snapshot.coverage = None
        snapshot.metric_quality = {}
    if data.metadata:
        data.metadata.snapshot_date = latest
        data.metadata.temporal_aggregation = 'yearly_monthly_mean'
        data.metadata.note += ' AQI năm = trung bình các AQI tháng hợp lệ, mỗi tháng có trọng số bằng nhau.'
    return data
