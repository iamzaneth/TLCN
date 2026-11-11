"""The interrupted dual-serving API is retired by the clean rebuild."""
from fastapi.testclient import TestClient
from app.main import create_app
from app.core.config import Settings
from app.repositories.history import HistoryRepository


def test_original_dashboard_paths_are_restored_without_dual_serving():
    app=create_app(Settings())
    assert isinstance(app.state.gold_repository,HistoryRepository)
    with TestClient(app) as c:
        assert c.get('/api/gold/v2/aqi/history').status_code==404
        assert '/api/gold/map' in app.openapi()['paths']
        assert '/api/gold/history' in app.openapi()['paths']
