"""Versioned CAMS model estimates; reference eligibility and source rows stay intact."""
from .engine import HOUR, check_hour, valid, hourly, daily, local_day_bounds

DERIVATION = 'cams-trapezoidal-hourly-mean-v1'
METHOD = 'cams-model-aqi-trapezoidal-v2'
PROFILE = 'cams_model_six_pollutants_v2'
METHODS = {
    METHOD: dict(profile=PROFILE, vertical={'pm25':'model_surface','pm10':'model_surface',
        'co':'model_level_60','no2':'model_level_60','so2':'model_level_60','o3':'model_level_60'}),
}


def method_policy(method_version):
    if method_version not in METHODS:
        raise ValueError('Only six-pollutant CAMS model AQI v2 is supported')
    return METHODS[method_version]
# Snapshot IDs may differ after a correction; semantic series identity may not.
COMPATIBLE = ('pollutant', 'metric_id', 'series_id', 'source_dataset', 'source_version', 'unit',
              'vertical_support', 'spatial_representation', 'source_resolution_minutes',
              'analysis_semantics')


def estimate(start, left, right, permitted=False):
    check_hour(start)
    end = start + HOUR
    result = dict(interval_start_utc=start, interval_end_utc=end, value=None,
                  derivation_method=DERIVATION, original_temporal_support='instantaneous',
                  temporal_support='estimated_hourly_mean', status='insufficient_data',
                  missing_reason=None, computable_after_utc=end,
                  input_timestamps=[start, end], input_snapshot_ids=[], source_qc=[])
    if not permitted:
        result.update(status='unsupported_method', missing_reason='source_contract_disallows_estimation')
    elif left is None or right is None:
        result['missing_reason'] = 'missing_endpoint'
    elif any(left.get(k) is None or left.get(k) != right.get(k) for k in COMPATIBLE):
        result.update(status='invalid_input', missing_reason='incompatible_endpoint_series')
    elif (left.get('hour_start_utc') != start or right.get('hour_start_utc') != end
          or any(r.get('temporal_support') != 'instantaneous' or r.get('source_resolution_minutes') != 60 for r in (left, right))):
        result.update(status='invalid_input', missing_reason='requires_consecutive_hourly_instants')
    elif any(r.get('quality_status') != 'ok' or not valid(r.get('value')) for r in (left, right)):
        result.update(status='invalid_input', missing_reason='invalid_endpoint_qc_or_value')
    elif any(r.get('input_snapshot_id') is None for r in (left,right)):
        result.update(status='invalid_input', missing_reason='missing_input_snapshot_lineage')
    elif left['unit'] != 'ug/m3':
        result.update(status='invalid_input', missing_reason='unsupported_unit')
    else:
        result.update(value=left['value']/2 + right['value']/2, status='eligible_model_estimate')
    if left and right:
        result.update(input_snapshot_ids=[left.get('input_snapshot_id'), right.get('input_snapshot_id')],
                      source_qc=[left.get('quality_status'), right.get('quality_status')],
                      spatial_coverage_ratio=min(r.get('spatial_coverage_ratio', 0) or 0 for r in (left,right)))
    return result


def model_readings(estimates, as_of=None, method_version=METHOD):
    """Private mathematical adapter; estimated facts retain their own temporal type."""
    policy = method_policy(method_version)
    readings = {}
    for (start, pollutant), row in estimates.items():
        if (pollutant not in policy['vertical'] or row.get('vertical_support') != policy['vertical'].get(pollutant)
                or row['status'] != 'eligible_model_estimate'
                or (as_of is not None and row['computable_after_utc'] > as_of)):
            continue
        readings[start,pollutant] = dict(row, temporal_support='hourly_mean',
            source_resolution_minutes=60, quality_status='ok', unit='ug/m3', reference_eligible=False)
    return readings


def calculate(period, at, estimates, as_of=None, method_version=METHOD):
    if period not in ('hourly','daily'):
        raise ValueError('Model AQI supports hourly/daily only')
    policy = method_policy(method_version)
    components, overall = (hourly if period == 'hourly' else daily)(at, model_readings(estimates, as_of, method_version), 'model_estimate')
    components = [c for c in components if c['pollutant'] in policy['vertical']]
    overall.update(method_version=method_version, applicability_profile=policy['profile'], aqi_origin='model_estimated',
                   temporal_support='estimated_hourly_mean', derivation_method=DERIVATION,
                   included_pollutants=list(policy['vertical']),
                   excluded_pollutants=[p for p in ('pm25','pm10','co','no2','so2','o3') if p not in policy['vertical']],
                   vertical_policy=policy['vertical'],
                   interpretation='CAMS model estimate; level-60 gases retain model-level support, not station-surface equivalence',
                   computable_after_utc=at+HOUR if period == 'hourly' else local_day_bounds(at)[1])
    if as_of is not None and as_of < overall['computable_after_utc']:
        overall.update(aqi=None, category=None, category_label=None, color=None,
                       dominant_pollutants=[],status='not_calculable',missing_reason='interval_not_yet_available')
        for component in components:
            component.update(sub_index=None,raw_index=None,status='not_calculable',missing_reason='interval_not_yet_available')
    return components, overall


def invalidation(changed):
    """Endpoint t affects interval t-1 and t, then PM windows ending through t+11."""
    from .engine import VN
    from datetime import timedelta
    if not changed: raise ValueError('Explicit changed endpoint inventory required')
    for h in changed: check_hour(h)
    first, last = min(changed)-HOUR, max(changed)+11*HOUR
    start = local_day_bounds(first.astimezone(VN).date())[0]
    end = local_day_bounds(last.astimezone(VN).date())[1]
    months=[]
    month=start.astimezone(VN).date().replace(day=1)
    while month < end.astimezone(VN).date():
        months.append((month.year,month.month))
        month=(month.replace(day=28)+timedelta(days=4)).replace(day=1)
    return dict(start_utc=start, end_utc=end, input_start_utc=start-11*HOUR,
                input_end_inclusive_utc=end, pm_end_exclusive=max(changed)+12*HOUR,
                months=months)


def plan_invalidations(changed):
    """Keep disjoint corrections independent instead of rebuilding intervening years."""
    if not changed:raise ValueError('Explicit changed endpoint inventory required')
    scopes=[]
    group=[]
    for hour in sorted(set(changed)):
        candidate=invalidation([hour])
        if group and candidate['start_utc'] > invalidation(group)['end_utc']:
            scopes.append(invalidation(group));group=[]
        group.append(hour)
    if group:scopes.append(invalidation(group))
    return scopes
