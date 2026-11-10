from datetime import datetime
from unittest.mock import patch
import pytest
from app.repositories.gold.dashboard_aqi import enrich_monthly, yearly_dashboard, mean
from app.repositories.gold.history import VN
from app.repositories.gold.model_aqi import METHOD
from app.schemas.dashboard import DashboardData, DashboardTrendRecord


def test_mean_preserves_zero_missing_and_fraction():
    assert mean([0, 101, None]) == 50.5
    assert mean([None]) is None


@pytest.mark.parametrize('source,method', [('cams', METHOD), ('waqi', 'native')])
def test_monthly_uses_unique_valid_daily_aqi(source, method):
    rows = [dict(month_local='2026-01-01', series_id='s', source=source,
                 aqi_method_version='native', applicability_profile='area_estimate')]
    daily = [dict(series_id='s', aqi_method_version=method, applicability_profile='area_estimate',
                  aqi_date_local=day, aqi=value)
             for day, value in [('2026-01-01', 0), ('2026-01-02', 101), ('2026-01-03', None)]
             for _ in range(6)]
    with patch('app.repositories.gold.dashboard_history.read_dashboard_history', return_value={'rows': daily}), patch('app.repositories.gold.model_aqi.enrich_dashboard'):
        enrich_monthly(None, {}, datetime(2026,1,1,tzinfo=VN), datetime(2026,2,1,tzinfo=VN), {}, rows)
    assert rows[0]['aqi'] == 50.5
    assert rows[0]['aqi_valid_days'] == 2
    assert rows[0]['aqi_origin'] == 'daily_aqi_mean'


def test_yearly_equal_month_weights_and_year_isolation():
    def row(day, aqi):
        return DashboardTrendRecord(province_code='01', date=day, aqi=aqi,
            pm25=None, pm10=None, co=None, no2=None, so2=None, o3=None)
    data = DashboardData(province_snapshots=[], emission_records=[], emission_sectors=[],
        dashboard_trend_records=[row('2025-01-01', None), row('2026-01-01',0),
                                 row('2026-02-01',101), row('2026-03-01', None)])
    result = yearly_dashboard(data)
    assert [r.aqi for r in result.dashboard_trend_records] == [None, 50.5]
    assert result.dashboard_trend_records[-1].metric_sample_counts['aqi'] == 2
