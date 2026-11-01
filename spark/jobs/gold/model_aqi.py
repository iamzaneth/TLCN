"""Additive release-scoped model facts; source/reference facts remain untouched."""
from datetime import timezone, timedelta
import json
from aqi.model import estimate, calculate, DERIVATION, METHOD, PROFILE, method_policy
from aqi.engine import HOUR, VN


def materialize_model(build):
    method = build.contract.get('model_aqi_method')
    policy = method_policy(method)
    if (build.contract.get('estimated_hourly_mean_method') != DERIVATION
            or build.contract.get('analysis_semantics') != 'EAC4_reanalysis'):
        raise ValueError('Unreviewed model estimation contract')
    if method == METHOD:
        if set(build.contract['pollutants'].values()) != set(policy['vertical']) or build.contract['vertical_support'] != policy['vertical']:
            raise ValueError('Six-pollutant contract must declare all six source metrics and their actual vertical support')
    if build.contract.get('model_aqi_profile', policy['profile']) != policy['profile']:
        raise ValueError('Source contract and model AQI profile differ')
    endpoints = getattr(build, 'model_endpoints', None)
    if endpoints is None: raise ValueError('CAMS endpoint adapter required')
    series = {}
    for row in endpoints:
        r = dict(row, source_version=build.contract['source_version'],
                 analysis_semantics=build.contract['analysis_semantics'])
        r['hour_start_utc'] = r['hour_start_utc'].replace(tzinfo=timezone.utc)
        series.setdefault(r['series_id'], {})[r['hour_start_utc'],r['pollutant']] = r
    estimates, hourly, daily = [], [], []
    lineage = json.dumps(dict(silver_snapshots=build.inputs, contract_sha256=build.contract_hash), sort_keys=True)
    for sid, inputs in series.items():
        derived = {}
        for pollutant in build.contract['pollutants'].values():
            prototype = next(r for (h,p),r in inputs.items() if p == pollutant)
            h = build.start-11*HOUR
            while h < build.end:
                row = estimate(h, inputs.get((h,pollutant)), inputs.get((h+HOUR,pollutant)), True)
                row.update(series_id=sid, pollutant=pollutant, metric_id=prototype['metric_id'],
                           source_dataset=prototype['source_dataset'], source_version=prototype['source_version'],
                           vertical_support=prototype['vertical_support'], unit=prototype['unit'],
                           spatial_representation=prototype['spatial_representation'])
                derived[h,pollutant] = row
                if h >= build.start:
                    estimates.append(dict(release_id=build.release_id,series_id=sid,metric_id=row['metric_id'],
                        pollutant=pollutant,interval_start_utc=h,interval_end_utc=h+HOUR,value=row['value'],
                        unit=row['unit'],derivation_method=DERIVATION,status=row['status'],missing_reason=row['missing_reason'],
                        computable_after_utc=row['computable_after_utc'],metadata_json=json.dumps(row,default=str,sort_keys=True),input_lineage_json=lineage))
                h += HOUR
        def record(period, at):
            components, overall = calculate(period, at, derived, method_version=method)
            return dict(release_id=build.release_id,series_id=sid,method_version=method,applicability_profile=policy['profile'],
                aqi_origin='model_estimated',aqi=overall['aqi'],category=overall['category'],color=overall['color'],
                status=overall['status'],missing_reason=overall['missing_reason'],
                computable_after_utc=overall['computable_after_utc'],
                metadata_json=json.dumps(dict(overall,components=components),default=str,sort_keys=True),input_lineage_json=lineage)
        h=build.start
        while h<build.end:
            hourly.append(dict(record('hourly',h),hour_start_utc=h));h+=HOUR
        day=build.start.astimezone(VN).date()
        while day<build.end.astimezone(VN).date():
            daily.append(dict(record('daily',day),aqi_date_local=day));day+=timedelta(days=1)
    build.write('fact_air_quality_hourly_estimated',estimates)
    build.write('fact_model_aqi_hourly',hourly)
    build.write('fact_model_aqi_daily',daily)
