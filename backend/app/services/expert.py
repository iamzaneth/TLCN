"""Expert analytics: descriptive statistics of published province-month aggregates.
Coverage is month availability, never native hourly completeness.
"""
from collections import defaultdict
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from math import isfinite, sqrt
from statistics import mean, median, stdev
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

VERSION = 'expert-monthly-v3-daily-weighted-aqi'

def metric_catalog(meta):
    from app.schemas.dashboard import MetricMetadata
    return {**meta.metrics, 'aqi': MetricMetadata(unit='AQI', quantity='index',
        display_name='AQI trung bình', display_resolution='monthly',
        conversion_method='mean(valid daily AQI); annual sum_daily_aqi / valid_days')}


class ExpertQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal['cams'] = 'cams'
    locations: list[str] = Field(min_length=1, max_length=8)
    metrics: list[str] = Field(min_length=1, max_length=4)
    start: date
    end: date
    min_coverage: float = Field(default=0.8, ge=0, le=1)
    min_pairs: int = Field(default=6, ge=3, le=120)
    rolling_window: int = Field(default=3, ge=2, le=12)
    comparison_year: int | None = Field(default=None, ge=1900, le=2200)
    timeline_id: str | None = None

    @model_validator(mode='after')
    def ordered(self):
        if self.start > self.end or self.end.year - self.start.year > 30:
            raise ValueError('Select an ordered period of at most 30 years')
        if self.start.day != 1:
            raise ValueError('Monthly analysis must start on the first day of a month')
        from calendar import monthrange
        if self.end.day != monthrange(self.end.year, self.end.month)[1]:
            raise ValueError('Monthly analysis must end on the last day of a month')
        if len(set(self.locations)) != len(self.locations) or len(set(self.metrics)) != len(self.metrics):
            raise ValueError('Duplicate locations or metrics')
        return self


def months(start, end):
    return [f'{n // 12:04d}-{n % 12 + 1:02d}' for n in range(start.year * 12 + start.month - 1, end.year * 12 + end.month)]


def quantile(values, p):
    return _quantile_sorted(sorted(values), p)


def _quantile_sorted(values, p):
    if not values: return None
    pos = (len(values) - 1) * p
    lo = int(pos)
    return values[lo] + (values[min(lo + 1, len(values) - 1)] - values[lo]) * (pos - lo)


def describe(values, expected):
    ordered = sorted(values)
    return dict(n=len(values), expected=expected, coverage=len(values) / expected if expected else None,
        mean=mean(values) if values else None, median=median(ordered) if values else None,
        minimum=min(values) if values else None, maximum=max(values) if values else None,
        std=stdev(values) if len(values) > 1 else None,
        **{key: _quantile_sorted(ordered, p) for key, p in [('p25', .25), ('p75', .75), ('p90', .9), ('p95', .95)]})


def ranks(values):
    """Average ranks for ties, preserving input order in O(n log n)."""
    ordered = sorted(range(len(values)), key=values.__getitem__)
    result = [0.0] * len(values)
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and values[ordered[end]] == values[ordered[start]]:
            end += 1
        rank = (start + 1 + end) / 2
        for offset in range(start, end):
            result[ordered[offset]] = rank
        start = end
    return result


def pearson(x, y):
    a, b = mean(x), mean(y)
    denom = sqrt(sum((v-a)**2 for v in x) * sum((v-b)**2 for v in y))
    return max(-1., min(1., sum((v-a)*(w-b) for v,w in zip(x,y)) / denom)) if denom else None


def analyze(data, query, *, include_correlations=True):
    meta = data.metadata
    if not meta or meta.source.lower() != query.source or not meta.published_timeline_id:
        raise ValueError('A published CAMS timeline is required')
    if query.timeline_id and query.timeline_id != meta.published_timeline_id:
        raise ValueError('Published timeline changed; reload the catalog')
    catalog = metric_catalog(meta)
    names = {p.province_code: p.province_name for p in data.province_snapshots}
    if any(m not in catalog or not catalog[m].unit for m in query.metrics):
        raise ValueError('Select supported metrics with published units')
    if any(code not in names for code in query.locations):
        raise ValueError('Unknown location')
    from app.services.analytics import METRICS
    calendar = months(query.start, query.end)
    calendar_set, locations = set(calendar), set(query.locations)
    by_month = {m: [i for i, key in enumerate(calendar) if int(key[5:]) == m] for m in range(1, 13)}
    by_year = {year: [i for i, key in enumerate(calendar) if int(key[:4]) == year]
               for year in range(query.start.year, query.end.year + 1)}
    grouped = defaultdict(list)
    zone = ZoneInfo(meta.timezone)
    for row in data.dashboard_trend_records:
        if row.province_code not in locations: continue
        at = row.date
        if isinstance(at, datetime):
            at = (at.replace(tzinfo=zone) if at.tzinfo is None else at.astimezone(zone))
        key = at.isoformat()[:7]
        if key not in calendar_set: continue
        for metric in query.metrics:
            value = getattr(row, METRICS.get(metric, metric), None)
            if value is None or not isfinite(value) or (row.metric_quality_reasons or {}).get(metric): continue
            weight = (row.metric_sample_counts or {}).get(metric, 1)
            if weight > 0: grouped[(row.province_code, metric, key)].append((value, weight))
    # Keep the original group/pair iteration order, including duplicate rows,
    # so weighted daily AQI sums retain exactly the same floating-point results.
    aqi_years = defaultdict(list)
    for (code, metric, key), pairs in grouped.items():
        if metric == 'aqi': aqi_years[(code, int(key[:4]))].append((key[5:], pairs))

    def daily_aqi(code, year, selected=None):
        supported = [pair for month, pairs in aqi_years[(code, year)]
                     if selected is None or month in selected for pair in pairs]
        days = sum(w for _, w in supported)
        total = sum(v*w for v, w in supported)
        return dict(mean=total/days if days else None, valid_days=days, sum_daily_aqi=total)

    series = []
    for code in query.locations:
        for metric in query.metrics:
            points = []
            for key in calendar:
                rows = grouped[(code, metric, key)]
                value = sum(v*w for v,w in rows)/sum(w for _,w in rows) if rows else None
                points.append(dict(date=key, value=value))
            values = [p['value'] for p in points if p['value'] is not None]
            stats = describe(values, len(calendar))
            eligible = bool(values) and stats['coverage'] >= query.min_coverage
            for i, point in enumerate(points):
                window = points[max(0, i-query.rolling_window+1):i+1]
                point['rolling'] = mean(p['value'] for p in window) if len(window)==query.rolling_window and all(p['value'] is not None for p in window) else None
            seasonal = [dict(month=m, **describe([points[i]['value'] for i in indices if points[i]['value'] is not None], len(indices))) for m, indices in by_month.items()]
            bins = []
            if values:
                lo, hi = min(values), max(values)
                width = (hi-lo)/8 if hi > lo else 1
                count = 8 if hi > lo else 1
                bins = [dict(min=lo+i*width, max=lo+(i+1)*width, count=0) for i in range(count)]
                for v in values: bins[min(int((v-lo)/width),count-1)]['count'] += 1
            comparison = None
            if query.comparison_year:
                # Same calendar-month support on each side, never compare full and partial years.
                selected_months = {p['date'][5:] for p in points if int(p['date'][:4])==query.comparison_year}
                a = [p['value'] for p in points if int(p['date'][:4])==query.comparison_year-1 and p['date'][5:] in selected_months and p['value'] is not None]
                b = [p['value'] for p in points if int(p['date'][:4])==query.comparison_year and p['value'] is not None]
                sa, sb = describe(a,len(selected_months)), describe(b,len(selected_months))
                if metric=='aqi':
                    for summary,y in ((sa,query.comparison_year-1),(sb,query.comparison_year)):
                        summary.update(daily_aqi(code, y, selected_months))
                ok = bool(a and b) and sa['coverage']>=query.min_coverage and sb['coverage']>=query.min_coverage
                delta = sb['mean']-sa['mean'] if ok else None
                comparison = dict(a=sa,b=sb,eligible=ok,delta=delta,percent=delta/abs(sa['mean'])*100 if ok and sa['mean'] else None)
            annual = [dict(year=year, **describe(
                [points[i]['value'] for i in indices if points[i]['value'] is not None], len(indices)))
                for year, indices in by_year.items()]
            for summary in annual:
                summary['eligible'] = bool(summary['n']) and summary['coverage'] >= query.min_coverage
                if metric=='aqi':
                    summary.update(**daily_aqi(code, summary['year']), aggregation_basis='eligible_daily_values')
            series.append(dict(annual=annual,location=code,name=names[code],metric=metric,unit=catalog[metric].unit,points=points,statistics=stats,eligible=eligible,seasonal=seasonal,histogram=bins,comparison=comparison))
    correlations = correlate(series, query) if include_correlations else []
    return dict(series=series,correlations=correlations,query=query.model_dump(mode='json'),metadata=dict(createdAt=datetime.now(timezone.utc).isoformat(),source=meta.source,timeline=meta.published_timeline_id,generation=meta.generation,timezone=meta.timezone,cadence='monthly',method=VERSION,metrics={m:catalog[m].model_dump(by_alias=True) for m in query.metrics},aggregation='Monthly AQI = mean of valid daily AQI; annual AQI = sum of eligible daily AQI / eligible days; annual statistics use requested calendar months only. Mean of valid monthly aggregates; quantiles: linear (type 7); sample standard deviation; rolling requires a complete consecutive window.',coverageDefinition='Valid province-month values / requested calendar months; not native sample completeness.'),limitations=['Dữ liệu mô hình tổng hợp theo tỉnh, không phải quan trắc trạm.','Thống kê trên giá trị tháng; không suy ra phân bố hoặc độ phủ theo giờ.','Tương quan không chứng minh quan hệ nhân quả.'])


def paired_points(a, b):
    return [dict(date=x['date'], x=x['value'], y=y['value'])
            for x, y in zip(a['points'], b['points']) if x['value'] is not None and y['value'] is not None]


def correlate(series, query, *, include_pairs=True):
    correlations = []
    for code in query.locations:
        local = [s for s in series if s['location']==code]
        for i, a in enumerate(local):
            for b in local[i+1:]:
                pairs = paired_points(a, b)
                enough = len(pairs)>=query.min_pairs and all(s['eligible'] for s in (a,b))
                x,y=[p['x'] for p in pairs],[p['y'] for p in pairs]
                r=pearson(x,y) if enough else None
                rho=pearson(ranks(x),ranks(y)) if enough else None
                correlations.append(dict(location=code,x=a['metric'],y=b['metric'],n=len(pairs),pearson=r,spearman=rho,pairs=pairs if include_pairs else [],reason=None if r is not None else 'Không đủ cặp/độ phủ hoặc chuỗi không biến thiên.'))
    return correlations
