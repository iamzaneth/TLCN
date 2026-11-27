from datetime import date, timedelta
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.auth import current_profile
from app.api.router import api_router
from app.services.exceedances.engine import Observation
from app.services.exceedances.regulatory import analysis_bounds, summarize_cams, summarize_regulatory


def observations(first, values, pollutant, **overrides):
    fields = dict(location_id='station-series', location_name='Trạm kiểm thử', province_code='01',
                  source='monitor', pollutant=pollutant, unit='µg/Nm³', basis='qcvn_standard',
                  measurement_type='measured', averaging_basis='validated_1h_mean')
    fields.update(overrides)
    return [
        Observation(**fields, start=first + timedelta(hours=hour), end=first + timedelta(hours=hour + 1),
                    value=value)
        for hour, value in enumerate(values) if value is not None
    ]


def test_pm25_uses_dated_limits_and_excludes_incomplete_days():
    start, end = date(2025, 12, 31), date(2026, 1, 2)
    first, _ = analysis_bounds(start, end, '24h')
    samples = observations(first, ([20] * 12 + [76] * 12) * 2 + [100] * 23, 'pm25')
    result = summarize_regulatory(samples, start, end, 'pm25', '24h', {'01': 'Hà Nội'}, 0)

    assert [rule.limit for rule in result.limits] == [50, 45]
    assert (result.evaluated, result.exceeded, result.days_with_exceedance) == (2, 1, 1)
    assert [(day.evaluated, day.exceeded) for day in result.timeline] == [(1, 0), (1, 1), (0, 0)]
    assert result.peak and result.peak.concentration == 48 and result.peak.amount == 3
    assert result.peak.start.date() == date(2026, 1, 1)
    assert result.areas[0].name == 'Hà Nội'


def test_hourly_uses_strict_limit_and_requires_verified_measurements():
    day = date(2026, 1, 2)
    first, _ = analysis_bounds(day, day, '1h')
    samples = observations(first, [200, 210, 220, None, 230], 'no2')
    result = summarize_regulatory(samples, day, day, 'no2', '1h', {}, 0)
    unknown = summarize_regulatory(
        observations(first, [230], 'no2', basis='unknown'), day, day, 'no2', '1h', {}, 0,
    )
    assert (result.evaluated, result.exceeded, result.episode_count) == (4, 3, 2)
    assert unknown.evaluated == 0 and unknown.exceeded is None


def test_rolling_8h_assigns_midnight_lookback_to_end_day_without_summing_hours():
    day = date(2026, 1, 2)
    first, _ = analysis_bounds(day, day, '8h')
    assert first.day == 1 and first.hour == 17
    result = summarize_regulatory(observations(first, [130] * 9, 'o3'), day, day, 'o3', '8h', {}, 0)

    assert result.evaluated == 2 and result.exceeded == 2
    assert result.days_with_exceedance == 1
    assert all(event.windows == 1 for event in result.episodes)


def test_regulatory_route_rejects_unlisted_period_and_regular_user():
    app = FastAPI()
    app.include_router(api_router)
    with TestClient(app) as client:
        path = '/api/exceedances/qcvn?start=2026-01-02&end=2026-01-02&pollutant=pm25&period=1h&timeline_id=gold'
        assert client.get(path).status_code == 401
        app.dependency_overrides[current_profile] = lambda: {'id': 'test', 'role': 'user'}
        assert client.get(path).status_code == 403
        app.dependency_overrides[current_profile] = lambda: {'id': 'test', 'role': 'expert'}
        assert client.get(path).status_code == 422


def test_historical_route_uses_assumed_cams_and_marks_retrospective_results():
    day = date(2003, 1, 1)
    first, _ = analysis_bounds(day, day, '24h')
    samples = observations(first, [20] * 12 + [100] * 12, 'pm25',
                           source='cams', measurement_type='modeled', published=True, publication_id='gold',
                           unit='µg/m³', basis='cams_assumed_standard', averaging_basis='assumed_cams_hourly')
    missing = summarize_cams([samples[:-1]], day, day, 'pm25', '24h', {}, 0)
    assert missing.evaluated == 0 and missing.exceeded is None

    app = FastAPI()
    app.include_router(api_router)
    app.state.dashboard_service = SimpleNamespace(
        get_regulatory_scope=lambda timeline: (timeline, [{'code': '01', 'name': 'Hà Nội'}]),
        get_cams_regulatory_series=lambda *args: iter([samples]),
    )
    app.dependency_overrides[current_profile] = lambda: {'id': 'test', 'role': 'expert'}
    with TestClient(app) as client:
        path = '/api/exceedances/qcvn?start=2003-01-01&end=2003-01-01&pollutant=pm25&period=24h&timeline_id=gold'
        result = client.get(path)
        assert result.status_code == 200
        assert client.get(path + '&data_basis=verified').status_code == 422

    payload = result.json()
    assert payload['data_basis'] == 'cams_assumed' and payload['policy'] == 'retrospective'
    assert (payload['evaluated'], payload['exceeded']) == (1, 1)
    assert payload['peak']['status'] == 'INDICATIVE'
    assert float(payload['peak']['concentration']) == 60
    assert float(payload['peak']['limit']) == 50
