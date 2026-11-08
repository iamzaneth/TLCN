from types import SimpleNamespace

from app.services.live.insights import assess


def location(source='waqi', aqi=123, freshness='fresh', validation='valid', dominant='pm25'):
    return SimpleNamespace(source=source, overall_aqi=aqi,
        freshness=SimpleNamespace(status=freshness), validation_status=validation,
        observed_at_utc='2026-11-08T00:00:00Z', collected_at_utc='2026-11-08T00:00:00Z',
        aqi_scheme=f'{source}-provider-reported-v1', dominant_pollutant=dominant)


def test_waqi_fresh_value_uses_published_scale_and_provider_dominant():
    result = assess(location())
    assert result['category'] == 'Không tốt cho nhóm nhạy cảm'
    assert result['dominant_pollutant'] == 'pm25'
    assert result['scale_reference'] == 'https://aqicn.org/scale/'


def test_stale_value_never_gets_current_health_guidance():
    result = assess(location(freshness='stale'))
    assert result['category'] is None and result['health_guidance'] is None
    assert 'đã cũ' in result['caveat']


def test_api_ninjas_does_not_use_waqi_health_thresholds():
    result = assess(location(source='api_ninjas'))
    assert result['category'] is None and result['health_guidance'] is None


def test_missing_aqi_is_not_interpreted():
    result = assess(location(aqi=None))
    assert result['summary'] is None and result['caveat'] == 'Không có AQI hợp lệ để diễn giải.'
