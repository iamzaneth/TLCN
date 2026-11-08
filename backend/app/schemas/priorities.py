"""Admin annual PM2.5 ranking contract."""
from pydantic import BaseModel

class PriorityRow(BaseModel):
    province_code: str
    province_name: str
    year: int
    annual_pm25: float | None
    unit: str
    rank: int | None
    who_level: str | None
    previous_year_pm25: float | None
    delta: float | None
    delta_percent: float | None
    valid_samples: int
    expected_samples: int | None
    missing_samples: int | None
    coverage: float | None
    eligible: bool
    reasons: list[str]
    source: str
    cadence_minutes: int | None
    series_id: str | None

class PrioritiesResponse(BaseModel):
    year: int
    years: list[int]
    rows: list[PriorityRow]
    source: str
    timeline_id: str
    compatibility_id: str
    release_ids: list[str]
    missing_scopes: list[dict]
    aggregation_method: str
    quality_policy: str
    limitations: str
