"""Admin exploration of pinned Climate TRACE facts at their original grain."""
from collections import defaultdict
from math import isfinite

from app.repositories.base import DataSourceUnavailable
from app.repositories.gold.serving import literal


class EmissionsRepository:
    def __init__(self, serving):
        self.serving = serving
        self.client = serving.client

    def _release(self, release_id):
        return self.serving.resolve(release_id)

    def catalog(self):
        release = self._release(None)
        aggregate = self.serving.table('fact_emission_aggregate_native', release)
        sources = self.serving.table('fact_emission_source_native', release)
        where = self.serving.release_filter(release)
        periods = self.client.query(
            'SELECT pollutant,period_type,year(period_start) year,count(*) periods,'
            "count_if(period_status='partial') partial_periods FROM " + aggregate +
            ' WHERE ' + where + " AND country_code='VNM' AND aggregation_level='totals'"
            ' GROUP BY 1,2,3 ORDER BY 1,2,3')
        source_options = self.client.query(
            'SELECT pollutant,year_label year,source_type,count(*) records FROM ' + sources +
            ' WHERE ' + where + ' GROUP BY 1,2,3 ORDER BY 1,2,3')
        sectors = self.client.query('SELECT DISTINCT sector FROM ' + sources +
                                    ' WHERE ' + where + ' ORDER BY sector')
        return dict(release_id=release['release_id'], periods=periods,
                    source_options=source_options, sectors=[r['sector'] for r in sectors])

    @staticmethod
    def _unit(rows):
        units = {r.get('unit') for r in rows}
        if len(units) > 1:
            raise DataSourceUnavailable('Emission units differ within selected scope')
        return next(iter(units), None)

    @staticmethod
    def _quantity(rows):
        values = [r['quantity_native'] for r in rows]
        if any(v is None or not isfinite(v) for v in values):
            raise DataSourceUnavailable('Invalid published emission quantity')
        return sum(values) if values else None

    def overview(self, pollutant, period_type, year, sector=None, release_id=None):
        release = self._release(release_id)
        table = self.serving.table('fact_emission_aggregate_native', release)
        where = (self.serving.release_filter(release) + " AND country_code='VNM' AND pollutant=" +
                 literal(pollutant) + ' AND period_type=' + literal(period_type))
        rows = self.client.query(
            'SELECT dataset_id,period_start,period_end,period_status,aggregation_level,sector,'
            'subsector,quantity_native,unit FROM ' + table + ' WHERE ' + where +
            " AND aggregation_level IN ('totals','sectors') ORDER BY period_start,aggregation_level,sector LIMIT 10001")
        if len(rows) > 10000 or len({r['dataset_id'] for r in rows}) > 1:
            raise DataSourceUnavailable('Ambiguous emission dataset scope')
        keys = [(str(r['period_start']), r['aggregation_level'], r['sector'], r['subsector']) for r in rows]
        if len(set(keys)) != len(keys):
            raise DataSourceUnavailable('Duplicate emission aggregate grain')
        unit = self._unit(rows)
        totals = [r for r in rows if r['aggregation_level'] == 'totals']
        selected = [r for r in totals if int(str(r['period_start'])[:4]) == year]
        # A partial year is compared only against the same reported months.
        months = {str(r['period_start'])[5:7] for r in selected}
        previous = [r for r in totals if int(str(r['period_start'])[:4]) == year - 1 and
                    (period_type == 'year' or str(r['period_start'])[5:7] in months)]
        total = self._quantity(selected)
        previous_total = self._quantity(previous) if len(previous) == len(selected) and selected else None
        partial = any(r['period_status'] != 'actual' for r in selected)
        comparable = not partial and all(r['period_status'] == 'actual' for r in previous)
        change = ((total - previous_total) / abs(previous_total) * 100
                  if comparable and total is not None and previous_total not in (None, 0) else None)
        sectors = defaultdict(list)
        for row in rows:
            if row['aggregation_level'] == 'sectors' and int(str(row['period_start'])[:4]) == year:
                sectors[row['sector']].append(row)
        breakdown = [dict(sector=code, quantity=self._quantity(items), periods=len(items))
                     for code, items in sectors.items()]
        breakdown.sort(key=lambda r: r['quantity'], reverse=True)
        trend = [dict(period=str(r['period_start']), quantity=r['quantity_native'],
                      partial=r['period_status'] != 'actual') for r in totals
                 if period_type == 'year' or int(str(r['period_start'])[:4]) == year]
        subsectors = []
        if sector:
            detail = self.client.query('SELECT subsector,period_start,quantity_native,unit FROM ' + table +
                ' WHERE ' + where + " AND aggregation_level='subsectors' AND sector=" + literal(sector) +
                ' AND year(period_start)=' + str(int(year)) + ' ORDER BY subsector,period_start LIMIT 10001')
            if len(detail) > 10000 or any(r.get('unit') != unit for r in detail):
                raise DataSourceUnavailable('Ambiguous emission subsector scope')
            if len({(r['subsector'], str(r['period_start'])) for r in detail}) != len(detail):
                raise DataSourceUnavailable('Duplicate emission subsector grain')
            groups = defaultdict(list)
            for row in detail:
                groups[row['subsector']].append(row)
            subsectors = sorted([dict(subsector=code, quantity=self._quantity(items), periods=len(items))
                                  for code, items in groups.items()], key=lambda r: r['quantity'], reverse=True)
        return dict(release_id=release['release_id'], pollutant=pollutant, period_type=period_type, year=year,
                    unit=unit, total=total, previous_total=previous_total, change_percent=change,
                    periods=len(selected), expected_periods=12 if period_type == 'month' else 1,
                    partial=partial, sectors=breakdown, trend=trend, subsectors=subsectors)

    def sources(self, pollutant, year, source_type, sector=None, search='', page=0, page_size=25, release_id=None):
        release = self._release(release_id)
        table = self.serving.table('fact_emission_source_native', release)
        filters = [self.serving.release_filter(release), 'pollutant=' + literal(pollutant),
                   'year_label=' + str(int(year)), 'source_type=' + literal(source_type)]
        if sector:
            filters.append('sector=' + literal(sector))
        if search:
            # strpos treats wildcard and quote characters literally.
            filters.append('strpos(lower(source_id),' + literal(search.strip().lower()) + ')>0')
        where = ' AND '.join(filters)
        summary = self.client.query(
            'SELECT count(*) records,count(DISTINCT source_id) sources,count(DISTINCT dataset_id) datasets,'
            'count(DISTINCT unit) units,min(unit) unit,count_if(unit IS NULL) unknown_units,'
            "count_if(period_status<>'actual') partial_records,max(quantity_native) maximum FROM " +
            table + ' WHERE ' + where)[0]
        if (summary['records'] != summary['sources'] or summary['datasets'] > 1 or summary['units'] > 1 or
                (summary['units'] and summary['unknown_units'])):
            raise DataSourceUnavailable('Ambiguous emission source scope')
        rows = self.client.query(
            'SELECT source_id,sector,subsector,quantity_native quantity,unit,period_status,'
            "CASE WHEN source_type='point-source' THEN latitude END latitude,"
            "CASE WHEN source_type='point-source' THEN longitude END longitude " +
            'FROM ' + table + ' WHERE ' + where +
            ' ORDER BY quantity_native DESC,source_id OFFSET ' + str(int(page * page_size)) +
            ' LIMIT ' + str(int(page_size)))
        return dict(release_id=release['release_id'], pollutant=pollutant, year=year, source_type=source_type,
                    unit=summary['unit'], records=summary['records'], maximum=summary['maximum'],
                    partial_records=summary['partial_records'], page=page, page_size=page_size, rows=rows)
