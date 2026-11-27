from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field
from app.services.exceedances.engine import Window
from app.services.exceedances.registry import Period, Policy, RegulatoryPeriod, Threshold, VERSION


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


ModelPollutant = Literal['pm25', 'pm10', 'so2', 'no2', 'o3', 'co']


@dataclass(frozen=True)
class ModelDailySamples:
    province_code: str
    province_name: str
    day: date
    values: tuple[float, ...]


class ModelLocation(BaseModel):
    code: str
    name: str


class ModelCatalog(BaseModel):
    start: date
    end: date
    timeline: str
    locations: list[ModelLocation]
    thresholds: dict[ModelPollutant, float | None]


class ModelDay(BaseModel):
    date: date
    evaluated: int = 0
    exceeded: int = 0


class ModelArea(BaseModel):
    code: str
    name: str
    evaluated_days: int
    exceeded_days: int
    rate: float


class ModelEpisode(BaseModel):
    province_code: str
    province_name: str
    start: date
    end: date
    days: int
    peak_date: date
    peak: float


class ModelExceedances(BaseModel):
    statistic: Literal['p80'] = 'p80'
    evaluated_days: int
    exceeded_days: int | None
    episode_count: int | None
    rate: float | None
    peak: ModelEpisode | None
    peak_excess: Decimal | None
    peak_percent: Decimal | None
    timeline: list[ModelDay]
    areas: list[ModelArea]
    episodes: list[ModelEpisode]
    episode_page_size: int


RegulatoryBasis = Literal['cams_assumed', 'verified']


class RegulatoryCatalog(BaseModel):
    timeline: str
    start: date
    end: date
    locations: list[ModelLocation]
    thresholds: list[Threshold]
    pollutants: list[ModelPollutant]


class RegulatoryArea(BaseModel):
    code: str
    name: str
    evaluated: int
    exceeded: int


class RegulatoryEpisode(BaseModel):
    location: str
    start: datetime
    end: datetime
    windows: int
    peak: Window


class RegulatoryAnalysis(BaseModel):
    period: RegulatoryPeriod
    data_basis: RegulatoryBasis
    policy: Policy
    limits: list[Threshold]
    evaluated: int
    exceeded: int | None
    days_with_exceedance: int | None
    episode_count: int | None
    peak: Window | None
    timeline: list[ModelDay]
    areas: list[RegulatoryArea]
    episodes: list[RegulatoryEpisode]
    page_size: int
