from app.core.config import Settings
from app.repositories.base import DashboardRepository


def create_dashboard_repository(settings: Settings) -> DashboardRepository:
    if settings.dashboard_data_source == "gold":
        from app.repositories.gold.client import TrinoClient
        from app.repositories.dashboard import DashboardRepository
        return DashboardRepository(TrinoClient(settings.gold_trino_uri, settings.gold_trino_user))


    raise ValueError(
        f"Unsupported DASHBOARD_DATA_SOURCE: {settings.dashboard_data_source!r}. "
        "Register a repository for this source before enabling it."
    )
