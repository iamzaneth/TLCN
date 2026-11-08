"""Annual CAMS province statistics from native published observation slots."""
import calendar
from datetime import datetime, timezone, timedelta
from math import isfinite

from app.repositories.gold.history import GoldHistoryRepository, VN
from app.repositories.gold.history_pages import batches
from app.repositories.base import DataSourceUnavailable


def who_level(value):
    for bound, label in ((5, 'AQG'), (10, 'IT-4'), (15, 'IT-3'), (25, 'IT-2'), (35, 'IT-1')):
        if value <= bound:
            return label
    return 'above-IT-1'


def _year_bounds(year):
    return (datetime(year, 1, 1, tzinfo=VN).astimezone(timezone.utc),
            datetime(year + 1, 1, 1, tzinfo=VN).astimezone(timezone.utc))


def _annual(history, context, year, provinces, lane):
    start, end = _year_bounds(year)
    segments, lower, upper, missing = history.select(context, start=start, end=end, source='cams',
                                                    applicability_profile='area_estimate', compatibility_id=lane)
    grouped = {}
    for batch in batches(segments):
        source = history.sql(batch, 'hourly', lower, upper, 'pm25', None, 'cams', None,
                             applicability_profile='area_estimate')
        if not source:
            continue
        # Gold's spine is hourly even when the source cadence is 3 hours. Count
        # only observed valid native slots; detect duplicate and off-grid values.
        valid = "value IS NOT NULL AND is_finite(value) AND value>=0 AND quality_status='ok' AND observation_time IS NOT NULL"
        sql = ("SELECT admin_code,series_id,unit,source_resolution_minutes,temporal_support,spatial_representation,"
               "count_if(" + valid + ") valid_samples, count(DISTINCT CASE WHEN " + valid + " THEN hour_start_utc END) distinct_samples, "
               "count_if(" + valid + " AND source_resolution_minutes=180 AND mod(hour(hour_start_utc),3)<>0) off_grid, "
               "sum(CASE WHEN " + valid + " THEN value END) value_sum "
               "FROM (" + source + ") h GROUP BY 1,2,3,4,5,6")
        for row in history.client.query(sql):
            grouped.setdefault(row['admin_code'], []).append(row)
    results = []
    for code, name in provinces.items():
        rows = grouped.get(code, [])
        identities = {(r['series_id'], r['unit'], r['source_resolution_minutes'], r['temporal_support'], r['spatial_representation']) for r in rows}
        reasons = []
        cadence = next(iter(identities))[2] if len(identities) == 1 else None
        expected = (366 if calendar.isleap(year) else 365) * 24 * 60 // cadence if cadence in (60, 180) else None
        valid = sum(int(r['valid_samples']) for r in rows)
        duplicates = any(int(r['valid_samples']) != int(r['distinct_samples']) for r in rows)
        # Batches partition disjoint published time intervals; duplicate identities
        # in different batches are safe, but duplicates inside a batch are not.
        if not rows: reasons.append('no_data')
        if len(identities) > 1: reasons.append('incompatible_series_or_method')
        if identities and (cadence not in (60, 180) or any(r['unit'] not in ('ug/m3', 'µg/m³', 'μg/m³') or r['temporal_support'] != 'instantaneous' or r['spatial_representation'] != 'area_estimate' for r in rows)):
            reasons.append('unsupported_contract')
        if duplicates or any(int(r['off_grid']) for r in rows): reasons.append('duplicate_or_off_grid')
        if missing: reasons.append('unpublished_or_withdrawn_scope')
        if expected is not None and valid != expected: reasons.append('incomplete_samples')
        if datetime.now(VN) < datetime(year + 1, 1, 1, tzinfo=VN): reasons.append('year_incomplete')
        total = sum(float(r['value_sum']) for r in rows if r['value_sum'] is not None)
        mean = total / valid if valid and len(identities) == 1 and isfinite(total) else None
        eligible = bool(mean is not None and not reasons and expected is not None)
        results.append(dict(province_code=code, province_name=name, year=year, annual_pm25=mean,
            unit='µg/m³', rank=None, who_level=who_level(mean) if eligible else None,
            valid_samples=valid, expected_samples=expected, missing_samples=max(0, expected-valid) if expected is not None else None,
            coverage=valid/expected if expected else None, eligible=eligible, reasons=reasons,
            source='CAMS', cadence_minutes=cadence, series_id=next(iter(identities))[0] if len(identities) == 1 else None))
    ranked = sorted((r for r in results if r['eligible']), key=lambda r: (-r['annual_pm25'], r['province_code']))
    previous = None
    for position, row in enumerate(ranked, 1):
        row['rank'] = previous['rank'] if previous and row['annual_pm25'] == previous['annual_pm25'] else position
        previous = row
    return results, missing


def priorities(serving, year=None):
    history = GoldHistoryRepository(serving)
    context = history.resolve(include_projection=False)
    segments = [s for s in context['segments'] if not s.get('withdrawn') and any(x['source_system']=='cams' and x['applicability_profile']=='area_estimate' for x in s['series'])]
    if not segments: raise DataSourceUnavailable('No published CAMS province timeline')
    years = sorted({y for s in segments for y in range(datetime.fromisoformat(s['start'].replace('Z','+00:00')).astimezone(VN).year,
                    (datetime.fromisoformat(s['end'].replace('Z','+00:00')) - timedelta(microseconds=1)).astimezone(VN).year + 1) if y < datetime.now(VN).year}, reverse=True)
    if not years: raise DataSourceUnavailable('No completed CAMS calendar year is published')
    if year is not None and year not in years: raise ValueError('Năm chưa hoàn chỉnh hoặc không có trong timeline CAMS đã công bố')
    def read_year(chosen):
        relevant = [s for s in segments if datetime.fromisoformat(s['start'].replace('Z','+00:00')) < _year_bounds(chosen)[1] and datetime.fromisoformat(s['end'].replace('Z','+00:00')) > _year_bounds(chosen)[0]]
        lanes = {s['compatibility_id'] for s in relevant}
        if len(lanes) != 1: raise ValueError('Năm có nhiều phiên phương pháp không tương thích; chưa thể xếp hạng')
        lane = next(iter(lanes))
        release = max(relevant, key=lambda s: s['end'])
        locs = history.client.query('SELECT admin_code,name FROM '+serving.table('dim_location', release)+' WHERE '+serving.release_filter(release)+" AND location_kind='province' ORDER BY admin_code")
        provinces = {r['admin_code']:r['name'] for r in locs}
        if len(provinces) != 34 or len(locs) != 34: raise DataSourceUnavailable('Published province dimension is not the 34-province geography')
        rows, missing = _annual(history, context, chosen, provinces, lane)
        return chosen, relevant, lane, provinces, rows, missing
    if year is not None:
        chosen, relevant, lane, provinces, rows, missing = read_year(year)
    else:
        fallback = None
        for candidate in years:
            try:
                current = read_year(candidate)
            except ValueError:
                continue
            if fallback is None: fallback = current
            if any(row['eligible'] for row in current[4]):
                fallback = current
                break
        if fallback is None: raise ValueError('Các năm CAMS có phương pháp không tương thích; chưa thể xếp hạng')
        chosen, relevant, lane, provinces, rows, missing = fallback
    previous = {}
    if chosen - 1 in years:
        previous_rows, _ = _annual(history, context, chosen - 1, provinces, lane)
        previous = {r['province_code']:r for r in previous_rows}
    for row in rows:
        old = previous.get(row['province_code'])
        compatible = (old and old['eligible'] and row['eligible'] and old['cadence_minutes'] == row['cadence_minutes']
                      and old['series_id'] == row['series_id'])
        baseline = old['annual_pm25'] if compatible else None
        delta = row['annual_pm25'] - baseline if baseline is not None else None
        row.update(previous_year_pm25=baseline, delta=delta, delta_percent=delta / baseline * 100 if delta is not None and baseline != 0 else None)
    return dict(year=chosen, years=years, rows=rows, source='CAMS', timeline_id=context['timeline_id'], compatibility_id=lane,
        release_ids=sorted({s['release_id'] for s in relevant}), missing_scopes=missing,
        aggregation_method='Trung bình các mẫu CAMS gốc hợp lệ, cadence cố định 1 giờ hoặc 3 giờ; năm lịch Việt Nam; lưới–tỉnh spherical-cea-intersection-v1.',
        quality_policy='Chỉ xếp hạng khi đủ 100% mẫu kỳ vọng, không trùng và cùng hợp đồng. Đây là quy tắc đầy đủ dữ liệu thận trọng của sản phẩm, không phải ngưỡng WHO.',
        limitations='CAMS là mô hình, không phải quan trắc trực tiếp; thống kê từ mẫu tức thời, không kết luận tuân thủ pháp luật hay rủi ro sức khỏe.')
