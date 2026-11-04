from datetime import date
from typing import Literal
from pydantic import BaseModel, Field
from app.services.exceedances.engine import Window
from app.services.exceedances.registry import Period, Policy, VERSION


class Candidate(BaseModel):
    location_id: str
    location_name: str
    province_code: str | None = None
    source: str
    pollutant: str
    value: float | None = None
    native_unit: str | None = None
    observed_at: str | None = None
    collected_at: str | None = None
    measurement_type: str
    averaging_basis: str
    status: Literal['NOT_EVALUABLE'] = 'NOT_EVALUABLE'
    reasons: list[str]
    candidate_count: int = 1
    publication_id: str | None = None


class Analysis(BaseModel):
    mode: Literal['live', 'historical']
    start: date
    end: date
    period: Period
    policy: Policy
    reference_version: str = VERSION
    publication_id: str | None = None
    candidate_count: int
    eligible_count: int = 0
    eligible_percentage: float | None = None
    evaluated_locations: int = 0
    exceeding_locations: int | None = None
    exceeding_windows: int | None = None
    exceeding_days: int | None = None
    message: str = 'Chưa đủ dữ liệu nồng độ phù hợp để đánh giá vượt ngưỡng QCVN.'
    candidates: list[Candidate]
    total: int
    limit: int
    offset: int
    windows: list[Window] = Field(default_factory=list)
    events: list[dict] = Field(default_factory=list)
    reasons: dict[str, int]
    scope: str
