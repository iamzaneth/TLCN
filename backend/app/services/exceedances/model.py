"""Operational exceedances of daily P80 from published CAMS province samples."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import get_args

from app.schemas.exceedances import ModelArea, ModelDailySamples, ModelDay, ModelEpisode, ModelExceedances, ModelPollutant
from app.services.expert import quantile

MODEL_POLLUTANTS = get_args(ModelPollutant)
MODEL_UNIT = 'µg/m³'
EPISODE_PAGE_SIZE = 15
ONE_DAY = timedelta(days=1)
P80 = Decimal('0.80')


def summarize_model(
    samples: list[ModelDailySamples],
    start: date,
    end: date,
    limit: Decimal,
    offset: int = 0,
) -> ModelExceedances:
    by_day = {day: ModelDay(date=day) for day in (start + i * ONE_DAY for i in range((end - start).days + 1))}
    names = {}
    values: dict[str, dict[date, Decimal]] = defaultdict(dict)
    for row in samples:
        if row.day not in by_day or not row.values:
            continue
        names[row.province_code] = row.province_name
        # Use the same linear percentile as Expert and compare before display rounding.
        value = quantile((Decimal(str(value)) for value in row.values), P80)
        values[row.province_code][row.day] = value

    areas = []
    events = []
    for code, series in values.items():
        name = names.get(code, code)
        evaluated = exceeded = 0
        current = None
        for day, value in sorted(series.items()):
            evaluated += 1
            by_day[day].evaluated += 1
            if value <= limit:
                continue
            exceeded += 1
            by_day[day].exceeded += 1
            if current is None or day - current.end != ONE_DAY:
                current = ModelEpisode(province_code=code, province_name=name, start=day, end=day,
                                       days=1, peak_date=day, peak=value)
                events.append(current)
            else:
                current.end = day
                current.days += 1
                if value > series[current.peak_date]:
                    current.peak = value
                    current.peak_date = day
        if exceeded:
            areas.append(ModelArea(code=code, name=name, evaluated_days=evaluated,
                                   exceeded_days=exceeded, rate=100 * exceeded / evaluated))

    areas.sort(key=lambda area: (-area.exceeded_days, -area.rate, area.code))
    events.sort(key=lambda event: (-event.end.toordinal(), -event.peak, event.province_code))
    evaluated = sum(day.evaluated for day in by_day.values())
    exceeded = sum(day.exceeded for day in by_day.values())
    peak = max(events, key=lambda event: values[event.province_code][event.peak_date], default=None)
    excess = values[peak.province_code][peak.peak_date] - limit if peak else None
    return ModelExceedances(
        evaluated_days=evaluated,
        exceeded_days=exceeded if evaluated else None,
        episode_count=len(events) if evaluated else None,
        rate=100 * exceeded / evaluated if evaluated else None,
        peak=peak,
        peak_excess=excess,
        peak_percent=100 * excess / limit if excess is not None else None,
        timeline=list(by_day.values()),
        areas=areas,
        episodes=events[offset:offset + EPISODE_PAGE_SIZE],
        episode_page_size=EPISODE_PAGE_SIZE,
    )
