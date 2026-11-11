import unittest
import pytest
from datetime import date,datetime,timezone
from unittest.mock import Mock,patch
from fastapi.testclient import TestClient
from app.core.config import Settings
from app.main import create_app
from app.repositories.base import DataSourceUnavailable
from app.repositories.sql import literal,ident,instant
from app.repositories.calendar import calendar_window
from app.repositories.gold.colors import concentration_metadata
from app.repositories.factory import create_dashboard_repository
from app.repositories.dashboard import DashboardRepository

def test_runtime_is_gold_only():
    assert isinstance(create_dashboard_repository(Settings()), DashboardRepository)
    with pytest.raises(ValueError):
        create_dashboard_repository(Settings(dashboard_data_source='parquet'))

def test_calendar_bounds_and_leap_year():
    assert calendar_window(date(2024, 2, 29)) == (date(2023, 3, 1), date(2024, 3, 1))
    assert calendar_window(date(2025, 12, 1)) == (date(2025, 1, 1), date(2026, 1, 1))

class ColorTests(unittest.TestCase):

    def test_six_fixed_unit_specific_scales(self):
        first = concentration_metadata('hourly_native_samples')
        self.assertEqual(len(first), 6)
        self.assertNotEqual(first['co'].map_scale.breakpoints, first['pm25'].map_scale.breakpoints)
        for metadata in first.values():
            self.assertEqual(metadata.unit, 'µg/m³')
            self.assertEqual(metadata.map_scale.version, 'analytical-concentration-colors-v1')
            self.assertEqual(metadata.map_scale.sample_count, 0)
            self.assertEqual(len(metadata.map_scale.breakpoints), 3)
        self.assertEqual(first['pm25'].map_scale.breakpoints, concentration_metadata('daily_available_sample_mean')['pm25'].map_scale.breakpoints)
