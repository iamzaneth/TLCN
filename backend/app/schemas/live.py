"""Public Live contract. Never serialize operational rows or private object paths."""
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

Source = Literal['waqi', 'api_ninjas']
Freshness = Literal['fresh', 'stale', 'unavailable', 'invalid', 'partially_valid']
SpatialStatus = Literal['valid', 'assigned', 'mismatch', 'ambiguous', 'out_of_coverage', 'invalid_coordinates', 'unverified', 'not_evaluated']


class Measurement(BaseModel):
    pollutant: str
    aqi: float | None = None
    concentration_native: float | None = None
    native_unit: str | None = None
    concentration_standard: float | None = None
    standard_unit: str | None = None


class FreshnessInfo(BaseModel):
    status: Freshness
    basis: Literal['observation', 'collection', 'unavailable']
    age_seconds: int | None = None
    threshold_seconds: int


class LiveLocation(BaseModel):
    id: str
    source: Source
    source_key: str
    display_name: str
    latitude: float | None = None
    longitude: float | None = None
    province_code: str | None = None
    province_name: str | None = None
    declared_province_code: str | None = None
    declared_province_name: str | None = None
    spatial_candidates: list[str] = Field(default_factory=list)
    spatial_representation: Literal['station', 'city_proxy']
    spatial_validation_status: SpatialStatus
    mapped: bool
    boundary_version: str
    verification_status: Literal['verified', 'unavailable', 'invalid', 'not_applicable'] = 'not_applicable'
    verification_issue: str | None = None
    serving_previous_verified: bool = False
    overall_aqi: float | None = None
    aqi_scheme: str
    applicability_profile: Literal['station_reference', 'proxy_estimate']
    dominant_pollutant: str | None = None
    measurements: list[Measurement] = Field(default_factory=list)
    weather: dict[str, float | None] = Field(default_factory=dict)
    observed_at_utc: datetime | None = None
    scheduled_at_utc: datetime | None = None
    collected_at_utc: datetime | None = None
    latest_collected_at_utc: datetime | None = None
    latest_snapshot_id: str | None = None
    snapshot_id: str | None = None
    attempt_number: int | None = None
    collection_status: Literal['succeeded', 'partial'] | None = None
    validation_status: Literal['valid', 'partial', 'invalid', 'unavailable']
    freshness: FreshnessInfo
    version: str


class Attribution(BaseModel):
    name: str
    url: str | None = None


class LiveDetail(LiveLocation):
    attribution: list[Attribution] = Field(default_factory=list)
    source_url: str | None = None
    measurement_semantics: str
    unit_contract_url: str | None = None
    historical_available: bool = False


class ProviderState(BaseModel):
    source: Source
    status: Literal['available', 'partial', 'unavailable']
    issues: list[str] = Field(default_factory=list)
    latest_run_status: str | None = None


class LiveLocations(BaseModel):
    generated_at_utc: datetime
    locations: list[LiveLocation]
    providers: list[ProviderState] = Field(default_factory=list)
    cache: dict[str, dict] = Field(default_factory=dict)
    summary: "LiveSummary | None" = None
    total: int
    limit: int
    offset: int


class ProviderCoverage(BaseModel):
    source: Source
    configured: int | None
    available: int
    fresh: int
    stale: int
    unavailable: int
    partially_valid: int
    invalid: int
    geographic_issues: int
    serving_status: Literal['available', 'partial', 'unavailable'] = 'available'
    verification_issues: list[str] = Field(default_factory=list)
    scheduler_status: Literal['healthy', 'failed', 'unknown'] = 'unknown'
    scheduler_checked_at_utc: datetime | None = None
    latest_successful_collection_utc: datetime | None = None
    latest_run_status: str | None = None
    expected_records: int | None = None
    successful_records: int | None = None
    failed_records: int | None = None


class LiveSummary(BaseModel):
    generated_at_utc: datetime
    providers: list[ProviderCoverage]
    diagnostics: list[LiveLocation]
    cache: dict[str, dict] = Field(default_factory=dict)


class LiveStatus(BaseModel):
    available: bool
    checked_at_utc: datetime
    data_source: Literal['supabase_operational'] = 'supabase_operational'
    cadence: Literal['hourly'] = 'hourly'
    realtime_table: str = 'live_location_events'
    realtime_configured: bool
    cache: dict[str, dict] = Field(default_factory=dict)
    configuration: dict[str, bool] = Field(default_factory=dict)
    error_code: str | None = None
    message: str
