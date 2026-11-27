from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from itertools import chain, groupby

from app.schemas.exceedances import ModelDay, RegulatoryAnalysis, RegulatoryArea, RegulatoryBasis, RegulatoryEpisode
from app.services.exceedances.engine import Observation, VN, Window, aggregate
from app.services.exceedances.registry import CATALOG, Policy, RegulatoryPeriod, RegulatoryPollutant

FIRST_APPLICABLE_DATE = min(rule.effective_start for rule in CATALOG)
PAGE_SIZE = 15


def analysis_bounds(start: date, end: date, period: RegulatoryPeriod) -> tuple[datetime, datetime]:
    first = datetime.combine(start, time(), VN)
    last = datetime.combine(end + timedelta(days=1), time(), VN)
    # Assign each rolling 8h window to the local day of its final hour.
    return (first - timedelta(hours=7) if period == '8h' else first), last


def summarize_regulatory(observations: list[Observation], start: date, end: date, pollutant: RegulatoryPollutant,
                         period: RegulatoryPeriod, province_names: dict[str, str], offset: int) -> RegulatoryAnalysis:
    first, last = analysis_bounds(start, end, period)
    windows = aggregate(observations, period, first, last, policy='applicable')
    return summarize_windows(windows, start, end, pollutant, period, province_names, offset, 'verified', 'applicable')


def summarize_cams(series: Iterable[list[Observation]], start: date, end: date, pollutant: RegulatoryPollutant,
                   period: RegulatoryPeriod, province_names: dict[str, str], offset: int) -> RegulatoryAnalysis:
    first, last = analysis_bounds(start, end, period)
    windows = chain.from_iterable(aggregate(rows, period, first, last, policy='retrospective') for rows in series)
    return summarize_windows(windows, start, end, pollutant, period, province_names, offset, 'cams_assumed', 'retrospective')


def summarize_windows(windows: Iterable[Window], start: date, end: date, pollutant: RegulatoryPollutant,
                      period: RegulatoryPeriod, province_names: dict[str, str], offset: int,
                      data_basis: RegulatoryBasis, policy: Policy) -> RegulatoryAnalysis:
    reference_start = max(start, FIRST_APPLICABLE_DATE) if policy == 'retrospective' else start
    reference_end = max(end, FIRST_APPLICABLE_DATE) if policy == 'retrospective' else end
    limits = [rule for rule in CATALOG if rule.pollutant == pollutant and rule.period == period
              and rule.effective_start <= reference_end
              and (rule.effective_end is None or reference_start < rule.effective_end)]
    by_day = {start + timedelta(days=i): ModelDay(date=start + timedelta(days=i))
              for i in range((end - start).days + 1)}
    evaluated_by_province, exceeded_by_province = Counter(), Counter()
    daily_exceedances = set()
    events = []
    evaluated = exceeded = 0
    peak = None
    for _, series in groupby(windows, key=lambda window: window.location_id):
        episode = None
        for window in series:
            if window.exceeded is None:
                episode = None
                continue
            day = (window.end.astimezone(VN) - timedelta(microseconds=1)).date()
            province = window.province_code
            evaluated += 1
            by_day[day].evaluated += 1
            if province:
                evaluated_by_province[province] += 1
            if not window.exceeded:
                episode = None
                continue
            exceeded += 1
            by_day[day].exceeded += 1
            daily_exceedances.add((window.location_id, day))
            if province:
                exceeded_by_province[province] += 1
            if peak is None or window.percentage > peak.percentage:
                peak = window
            if episode is None or episode.end != window.start or period == '8h':
                episode = RegulatoryEpisode(location=window.location_name, start=window.start,
                                            end=window.end, windows=1, peak=window)
                events.append(episode)
            else:
                episode.end = window.end
                episode.windows += 1
                if window.percentage > episode.peak.percentage:
                    episode.peak = window

    areas = [RegulatoryArea(code=code, name=province_names.get(code, code),
                            evaluated=evaluated_by_province[code], exceeded=count)
             for code, count in exceeded_by_province.most_common()]
    events.sort(key=lambda event: (event.end, event.start, event.location, event.peak.location_id), reverse=True)
    return RegulatoryAnalysis(
        period=period, data_basis=data_basis, policy=policy, limits=limits,
        evaluated=evaluated, exceeded=exceeded if evaluated else None,
        days_with_exceedance=len(daily_exceedances) if evaluated else None,
        episode_count=len(events) if evaluated else None, peak=peak, timeline=list(by_day.values()),
        areas=areas, episodes=events[offset:offset + PAGE_SIZE], page_size=PAGE_SIZE,
    )
