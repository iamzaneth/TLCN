"""Verified QCVN Table 1. End dates are exclusive; dates are Vietnam local."""
from datetime import date
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel

REGULATION = 'QCVN 05:2023/BTNMT'
VERSION = 'qcvn05-table1-v1'
SOURCE = 'https://datafiles.chinhphu.vn/cpp/files/vbpq/2023/3/01-btnmt-qc05.pdf'
Period = Literal['1h', '8h', '24h', 'annual']
RegulatoryPeriod = Literal['1h', '8h', '24h']
RegulatoryPollutant = Literal['pm25', 'pm10', 'so2', 'no2', 'co', 'o3', 'tsp']
Policy = Literal['applicable', 'retrospective']


class Threshold(BaseModel):
    regulation: str = REGULATION
    pollutant: str
    period: Period
    limit: Decimal
    unit: str = 'µg/Nm³'
    effective_start: date = date(2023, 9, 12)
    effective_end: date | None = None
    source: str = SOURCE
    method_version: str = VERSION


TABLE = {
    'so2': {'1h': 350, '24h': 125, 'annual': 50},
    'co': {'1h': 30000, '8h': 10000},
    'no2': {'1h': 200, '24h': 100, 'annual': 40},
    'o3': {'1h': 200, '8h': 120},
    'tsp': {'1h': 300, '24h': 200, 'annual': 100},
    'pm10': {'24h': 100, 'annual': 50},
    'pm25': {'24h': 50, 'annual': 25},
}
CATALOG = [Threshold(pollutant=p, period=w, limit=v,
    effective_end=date(2026, 1, 1) if (p, w) == ('pm25', '24h') else None)
    for p, periods in TABLE.items() for w, v in periods.items()]
CATALOG.append(Threshold(pollutant='pm25', period='24h', limit=45, effective_start=date(2026, 1, 1)))


def registry_payload():
    return dict(
        regulation=REGULATION, version=VERSION, thresholds=CATALOG,
        policies=['retrospective', 'applicable'], historical_regulations_verified=False,
        retrospective_label=f'Đối chiếu hồi cứu theo {REGULATION}',
        completeness_policy='Project analytical policy: 100% validated hourly intervals; not an official regulatory completeness rule.',
        eight_hour_method='Project rolling 8-hour windows, hourly step; not an asserted official window anchoring rule.',
    )


def threshold(pollutant: str, period: Period, day: date, policy: Policy = 'retrospective') -> Threshold | None:
    # Retrospective pre-2023 comparisons use the initial reference, never claim
    # that this regulation was legally in force. Later changes remain dated.
    reference_day = max(day, date(2023, 9, 12)) if policy == 'retrospective' else day
    return next((r for r in CATALOG if r.pollutant == pollutant and r.period == period
                 and r.effective_start <= reference_day and (r.effective_end is None or reference_day < r.effective_end)), None)
