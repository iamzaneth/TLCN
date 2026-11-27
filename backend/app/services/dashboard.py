from collections import OrderedDict
from datetime import date, datetime
from threading import Lock
from app.services.analytics import AnalyticsQuery, DashboardAnalytics, build_analytics
from app.repositories.base import DashboardRepository
from app.schemas.dashboard import AdminDashboardData, DashboardData
from app.schemas.exceedances import ModelDailySamples, ModelPollutant
from app.services.admin_projection import project_admin_dashboard
from app.services.temporal import DashboardQuery
from app.services.exceedances.registry import RegulatoryPollutant


class DashboardService:
    def __init__(self, repository: DashboardRepository) -> None:
        self._repository = repository
        self._analytics_cache = OrderedDict()
        self._analytics_lock = Lock()

    def get_dashboard(self, query: DashboardQuery | None = None) -> DashboardData:
        # Source-specific generation, queries and caching belong in repositories.
        return self._repository.get_dashboard(query) if query else self._repository.get_dashboard()

    def get_admin_dashboard(self, query: DashboardQuery | None = None) -> AdminDashboardData:
        admin_reader = getattr(self._repository, "get_admin_dashboard", None)
        if callable(admin_reader):
            return admin_reader(query) if query else admin_reader()
        return project_admin_dashboard(self.get_dashboard(query))

    def get_dashboard_payload(self,query: DashboardQuery | None = None,admin=False):
        reader=getattr(self._repository,'get_dashboard_payload',None)
        if callable(reader):return reader(query,admin=admin)
        data=self.get_admin_dashboard(query) if admin else self.get_dashboard(query)
        return data.model_dump_json(by_alias=True,exclude_unset=True).encode()

    def get_expert_catalog(self):
        return self._repository.get_expert_catalog()

    def get_model_daily_samples(self, start: date, end: date, pollutant: ModelPollutant,
                                timeline_id: str, province_code: str | None = None) -> list[ModelDailySamples]:
        return self._repository.get_model_daily_samples(start, end, pollutant, timeline_id, province_code)

    def get_regulatory_scope(self, timeline_id: str | None = None):
        return self._repository.get_regulatory_scope(timeline_id)

    def get_regulatory_observations(self, start: datetime, end: datetime, pollutant: RegulatoryPollutant,
                                    timeline_id: str, province_code: str | None):
        return self._repository.get_regulatory_observations(start, end, pollutant, timeline_id, province_code)

    def get_cams_regulatory_series(self, start: datetime, end: datetime, pollutant: RegulatoryPollutant,
                                  timeline_id: str, province_code: str | None):
        return self._repository.get_cams_regulatory_series(start, end, pollutant, timeline_id, province_code)

    def get_analytics(self, query: AnalyticsQuery, temporal_query: DashboardQuery | None = None) -> DashboardAnalytics:
        if temporal_query is not None:
            data = self._repository.get_dashboard(temporal_query)
            return build_analytics(data, query, temporal_query.resolution)
        reader = getattr(self._repository, 'get_analytics', None)
        if callable(reader):
            return reader(query)
        # Read before consulting the cache: outages and generation changes must
        # remain visible. Legacy repository's unbounded read is its monthly view.
        data = self._repository.get_dashboard()
        generation = data.metadata.generation if data.metadata else None
        key = (generation, query.model_dump_json())
        if generation is not None:
            with self._analytics_lock:
                if key in self._analytics_cache:
                    self._analytics_cache.move_to_end(key)
                    return self._analytics_cache[key].model_copy(deep=True)
        result = build_analytics(data, query)
        if generation is not None:
            with self._analytics_lock:
                self._analytics_cache[key] = result
                self._analytics_cache.move_to_end(key)
                while len(self._analytics_cache) > 32:
                    self._analytics_cache.popitem(last=False)
        return result.model_copy(deep=True)
