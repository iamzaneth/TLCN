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
from app.repositories.priorities import who_level

class EmptyDashboard:

    def get_dashboard(self, query=None):
        raise DataSourceUnavailable('configured source down')

class GoldTests(unittest.TestCase):

    def test_literals_and_identifiers(self):
        self.assertEqual(literal("a'b"), "'a''b'")
        with self.assertRaises(ValueError):
            ident('gold;drop')
        with self.assertRaises(ValueError):
            instant('2026-01-01T00:00:00')

    def test_no_sample_fallback_and_api_parameter_validation(self):
        app = create_app(Settings(), EmptyDashboard())
        with TestClient(app) as client:
            with patch.object(app.state.gold_repository.client, 'query', side_effect=DataSourceUnavailable('down')):
                self.assertEqual(client.get('/api/history/series').status_code, 503)
            self.assertEqual(client.get('/api/history/series?granularity=invalid').status_code, 422)
            self.assertEqual(client.get('/api/history/series?limit=999999').status_code, 422)
