from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.auth import current_profile
from app.api.router import api_router
from app.schemas.exceedances import ModelDailySamples
from app.services.exceedances.model import summarize_model


def data(*points):
    return [ModelDailySamples(code, code, date(2025, 1, day), values) for code, day, values in points]


def test_model_exceedances_use_valid_province_days_and_break_events_at_gaps():
    rows = data(
        ('01', 1, (60,)), ('01', 2, (80,)), ('01', 3, ()), ('01', 4, (55,)),
        ('01', 5, (50,)), ('02', 3, (65,)),
    )
    result = summarize_model(rows, date(2025, 1, 1), date(2025, 1, 5), Decimal('50'))

    assert result.exceeded_days == 4
    assert result.evaluated_days == 5
    assert result.rate == 80
    assert result.episode_count == 3
    assert result.peak and result.peak.days == 2 and result.peak.peak_date == date(2025, 1, 2)
    assert result.peak_excess == 30 and result.peak_percent == 60
    assert [(day.exceeded, day.evaluated) for day in result.timeline] == [(1, 1), (1, 1), (1, 1), (1, 1), (0, 1)]
    assert [(area.code, area.exceeded_days) for area in result.areas] == [('01', 3), ('02', 1)]


def test_model_exceedances_distinguish_missing_data_from_zero():
    day = date(2025, 1, 1)
    missing = summarize_model(data(('01', 1, ())), day, day, Decimal('50'))
    zero = summarize_model(data(('02', 1, (50,))), day, day, Decimal('50'))

    assert missing.exceeded_days is None and missing.rate is None
    assert zero.exceeded_days == 0 and zero.rate == 0
    assert missing.episodes == zero.episodes == []


def test_model_exceedances_use_exact_linear_p80_for_the_threshold():
    day = date(2025, 1, 1)
    rows = data(('01', 1, (4, 8, 1, 3, 2)))
    exceeded = summarize_model(rows, day, day, Decimal('4'))
    at_threshold = summarize_model(rows, day, day, Decimal('4.8'))

    assert exceeded.statistic == 'p80'
    assert exceeded.exceeded_days == 1
    assert exceeded.peak and exceeded.peak.peak == 4.8
    assert exceeded.peak_excess == Decimal('0.8')
    assert at_threshold.exceeded_days == 0


def test_model_exceedance_routes_enforce_role_boundaries():
    app = FastAPI()
    app.include_router(api_router)
    app.state.dashboard_data_source = 'gold'
    app.state.dashboard_service = SimpleNamespace(get_expert_catalog=lambda: {
        'start': '2025-01-01', 'end': '2025-12-31', 'timeline': 'published',
        'locations': [], 'metrics': {},
    })
    query = {
        'start': '2025-01-01', 'end': '2025-01-01', 'pollutant': 'pm25',
        'timeline_id': 'published', 'threshold': '0',
    }
    admin_url = '/api/admin/exceedances/model'
    expert_url = '/api/expert/exceedances/model'
    shared_url = '/api/exceedances/model'
    standards_url = '/api/exceedances/standards'

    with TestClient(app) as client:
        for url in (admin_url, expert_url, shared_url):
            assert client.get(url + '/catalog').status_code == 401
            assert client.get(url, params=query).status_code == 401
        assert client.get(standards_url).status_code == 401
        for role, admin_status, expert_status in (('user', 403, 403), ('expert', 403, 200), ('admin', 200, 200)):
            def profile():
                return {'id': 'verified', 'role': role}

            app.dependency_overrides[current_profile] = profile
            for url, status in ((admin_url, admin_status), (expert_url, expert_status), (shared_url, expert_status)):
                assert client.get(url + '/catalog').status_code == status
                assert client.get(url, params=query).status_code == (422 if status == 200 else status)
            assert client.get('/api/standards/catalog').status_code == admin_status
            assert client.get(standards_url).status_code == expert_status
            assert client.get('/api/exceedances/summary').status_code == (422 if expert_status == 200 else expert_status)
            assert client.get('/api/admin/exceedances/quality').status_code == (422 if admin_status == 200 else admin_status)
            if expert_status == 200:
                assert client.get(standards_url).json() == client.get('/api/expert/standards').json()
            if admin_status == 200:
                assert client.get(standards_url).json() == client.get('/api/standards/catalog').json()
