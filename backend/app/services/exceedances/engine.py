"""Strict analytical completeness policy, NOT an official monitoring protocol.

Verified assessment requires complete, validated hourly interval means.
An explicit historical CAMS assumption supports indicative comparisons.
"""
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime
from .registry import Period, Policy, threshold

VN = ZoneInfo('Asia/Ho_Chi_Minh')
METHOD = 'qcvn-complete-intervals-v1'
Status = Literal['COMPARABLE', 'INDICATIVE', 'NOT_EVALUABLE']


class Observation(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    location_id: str
    province_code: str | None = None
    location_name: str = ''
    source: str
    pollutant: str
    start: AwareDatetime
    end: AwareDatetime
    collected_at: AwareDatetime | None = None
    value: Decimal | None = None
    unit: str | None = None
    basis: Literal['qcvn_standard', 'cams_assumed_standard', 'actual', 'unknown'] = 'unknown'
    temperature_k: Decimal | None = None
    pressure_pa: Decimal | None = None
    conversion_verified: bool = False
    measurement_type: Literal['measured', 'modeled', 'index', 'unknown'] = 'unknown'
    averaging_basis: str = 'unknown'
    valid: bool = True
    interpolated: bool = False
    publication_id: str | None = None
    published: bool = False
    provenance: str = ''


class Window(BaseModel):
    location_id: str
    province_code: str | None = None
    location_name: str
    source: str
    pollutant: str
    period: Period
    start: datetime
    end: datetime
    status: Status = 'NOT_EVALUABLE'
    reasons: list[str] = Field(default_factory=list)
    concentration: Decimal | None = None
    limit: Decimal | None = None
    unit: str = 'µg/Nm³'
    exceeded: bool | None = None
    amount: Decimal | None = None
    ratio: Decimal | None = None
    percentage: Decimal | None = None
    completeness: float = 0
    valid_inputs: int = 0
    candidate_inputs: int = 0
    measurement_type: str
    method_version: str = METHOD
    regulation: str = 'QCVN 05:2023/BTNMT'
    policy: Policy
    publication_id: str | None = None
    provenance: str


def normalized(o: Observation) -> Decimal:
    if o.value is None or not o.value.is_finite() or o.value < 0:
        raise ValueError('missing_or_invalid_concentration')
    if o.unit in ('µg/Nm³', 'ug/Nm3') and o.basis == 'qcvn_standard':
        return o.value
    if o.basis == 'cams_assumed_standard' and assumed_cams(o) and o.unit in ('µg/m³', 'ug/m3'):
        return o.value
    if o.unit in ('µg/m³', 'ug/m3') and o.basis == 'actual' and o.conversion_verified:
        if not o.temperature_k or not o.pressure_pa or o.temperature_k <= 0 or o.pressure_pa <= 0:
            raise ValueError('temperature_pressure_required')
        return o.value * (o.temperature_k / Decimal('298.15')) * (Decimal('101325') / o.pressure_pa)
    raise ValueError('unverified_reference_volume')


def assumed_cams(o: Observation) -> bool:
    return (o.source == 'cams' and o.measurement_type == 'modeled' and o.published
            and bool(o.publication_id) and o.averaging_basis == 'assumed_cams_hourly')


def eligibility(o: Observation) -> list[str]:
    reasons = []
    if o.source == 'waqi' or o.measurement_type == 'index': reasons.append('aqi_is_not_concentration')
    if o.measurement_type not in ('measured', 'modeled'): reasons.append('unknown_measurement_type')
    if not o.valid: reasons.append('quality_failure')
    if ((o.averaging_basis != 'validated_1h_mean' and not assumed_cams(o))
            or o.end-o.start != timedelta(hours=1) or o.start.minute or o.start.second or o.start.microsecond):
        reasons.append('unverified_hourly_mean')
    if o.interpolated: reasons.append('interpolated_not_independent')
    if o.source == 'cams' and (not o.published or not o.publication_id): reasons.append('unpublished_or_unpinned_gold')
    try: normalized(o)
    except ValueError as exc: reasons.append(str(exc))
    return reasons


def aggregate(observations: list[Observation], period: Period, start: datetime, end: datetime,
              policy: Policy = 'retrospective') -> list[Window]:
    """Bounds must be complete local days/years for those periods; end exclusive.
    8h rolling windows advance one hour, fully contained in requested bounds.
    Duplicates fail the affected window closed, including conflicting corrections.
    """
    if start.tzinfo is None or end.tzinfo is None or end <= start:
        raise ValueError('aware ordered bounds required')
    if any(t.minute or t.second or t.microsecond for t in (start, end)):
        raise ValueError('whole-hour boundaries required')
    local = start.astimezone(VN)
    if period in ('24h', 'annual') and (local.hour or local.minute or local.second or local.microsecond):
        raise ValueError('local calendar boundary required')
    if period == 'annual' and (local.month, local.day) != (1, 1):
        raise ValueError('local calendar year required')
    groups = defaultdict(list)
    for o in observations:
        groups[(o.location_id, o.source, o.pollutant, o.publication_id)].append(o)
    output = []
    for series in groups.values():
        first = series[0]
        mixed_contract = len({(o.measurement_type, o.province_code, o.unit, o.basis, o.provenance) for o in series}) != 1
        by_hour = defaultdict(list)
        for observation in series:
            slot = observation.start.replace(minute=0, second=0, microsecond=0)
            by_hour[slot].append((observation, eligibility(observation)))
        cursor = start
        while cursor < end:
            hours = {'1h': 1, '8h': 8, '24h': 24}.get(period)
            stop = cursor + timedelta(hours=hours) if hours else cursor.astimezone(VN).replace(year=cursor.astimezone(VN).year+1)
            if stop > end: break
            expected = int((stop-cursor).total_seconds()/3600)
            inputs = [item for hour in range(expected) for item in by_hour.get(cursor + timedelta(hours=hour), ())]
            reasons = sorted({reason for _, errors in inputs for reason in errors})
            if mixed_contract: reasons.append('mixed_series_contract')
            valid = [o for o, errors in inputs if not errors]
            unique = {o.start for o in valid}
            if len({o.start for o, _ in inputs}) != len(inputs): reasons.append('duplicate_interval')
            if len(unique) != expected: reasons.append('incomplete_window')
            rule = threshold(first.pollutant, period, cursor.astimezone(VN).date(), policy)
            if rule is None: reasons.append('no_applicable_threshold')
            if rule and threshold(first.pollutant, period, (stop-timedelta(microseconds=1)).astimezone(VN).date(), policy) != rule:
                reasons.append('threshold_changes_within_window')
            w = Window(location_id=first.location_id, location_name=first.location_name, province_code=first.province_code,
                source=first.source, pollutant=first.pollutant, period=period, start=cursor, end=stop,
                reasons=reasons, completeness=min(len(unique)/expected, 1), valid_inputs=len(unique), candidate_inputs=len(inputs),
                measurement_type=first.measurement_type, policy=policy, limit=rule.limit if rule else None,
                publication_id=first.publication_id, provenance=first.provenance)
            if not reasons:
                value = sum((normalized(o) for o in valid), Decimal(0))/expected
                # Compare unrounded Decimal values; rounding is a display concern.
                w.concentration = value
                w.status = 'INDICATIVE' if first.measurement_type == 'modeled' else 'COMPARABLE'
                w.exceeded = value > rule.limit
                w.amount = max(value-rule.limit, Decimal(0))
                w.ratio = value/rule.limit
                w.percentage = max((w.ratio-1)*100, Decimal(0))
            output.append(w)
            cursor = cursor+timedelta(hours=1) if period == '8h' else stop
    return output


def episodes(windows: list[Window], now: datetime) -> list[dict]:
    """Hourly durations, daily streaks; 8h/annual only list averaging windows."""
    groups = defaultdict(list)
    for w in windows:
        groups[(w.location_id, w.source, w.pollutant, w.period, w.status, w.publication_id)].append(w)
    result = []
    for series in groups.values():
        current = None
        series.sort(key=lambda x: x.start)
        for w in series:
            if w.exceeded is not True:
                current = None
                continue
            if current is None or current['end'] != w.start or w.period not in ('1h', '24h'):
                current = dict(location_id=w.location_id, source=w.source, pollutant=w.pollutant, period=w.period,
                    start=w.start, end=w.end, windows=1, peak=w.concentration, status=w.status,
                    observed_hours=1 if w.period == '1h' else None, exceeding_days=1 if w.period == '24h' else None,
                    end_state='unknown')
                result.append(current)
            else:
                current['end'] = w.end
                current['windows'] += 1
                current['peak'] = max(current['peak'], w.concentration)
                if w.period == '1h': current['observed_hours'] += 1
                if w.period == '24h': current['exceeding_days'] += 1
        for event in [e for e in result if e['location_id'] == series[0].location_id and e['source'] == series[0].source and e['pollutant'] == series[0].pollutant and e['period'] == series[0].period]:
            following = next((w for w in series if w.start == event['end'] and w.exceeded is False), None)
            if following: event['end_state'] = 'ended'
            elif series[-1].end == event['end'] and timedelta(0) <= now-event['end'] <= timedelta(hours=1): event['end_state'] = 'ongoing'
    return result
