from datetime import date, datetime
from typing import Protocol
from collections.abc import Iterator

from app.schemas.dashboard import DashboardData
from app.schemas.exceedances import ModelDailySamples, ModelPollutant
from app.services.exceedances.engine import Observation
from app.services.exceedances.registry import RegulatoryPollutant
from app.services.temporal import DashboardQuery


class DashboardRepository(Protocol):
    """Each source maps its own records to this source-independent contract."""

    def get_dashboard(self, query: DashboardQuery | None = None) -> DashboardData:
        """Read a snapshot; raise DataSourceUnavailable for source outages."""
        ...

    def get_model_daily_samples(self, start: date, end: date, pollutant: ModelPollutant,
                                timeline_id: str, province_code: str | None = None) -> list[ModelDailySamples]:
        ...

    def get_regulatory_scope(self, timeline_id: str | None = None) -> tuple[str, list[dict]]:
        ...

    def get_regulatory_observations(self, start: datetime, end: datetime, pollutant: RegulatoryPollutant,
                                    timeline_id: str, province_code: str | None) -> list[Observation]:
        ...

    def get_cams_regulatory_series(self, start: datetime, end: datetime, pollutant: RegulatoryPollutant,
                                  timeline_id: str, province_code: str | None) -> Iterator[list[Observation]]:
        ...


class DataSourceUnavailable(Exception):
    """A configured source could not be read; never substitute generated values."""

    def __init__(self, message: str, code: str = 'history_service_unavailable'):
        super().__init__(message)
        self.code = code
