"""Admin exploration of pinned Climate TRACE facts at their original grain."""
from collections import defaultdict
from math import cos, isfinite, radians, asin, sin, sqrt

from app.repositories.base import DataSourceUnavailable
from app.repositories.sql import literal


class EmissionsRepository:
    def __init__(self, history):
        self.history = history
        self.client = history.client

    def _release(self, publication_id):
        context = self.history.resolve(publication_id)
        return dict(context, release_id=context['publication_id'])

    def _table(self, product, context):
        # Business projections over one clean canonical emissions product. No
        # alternate tables, release registry or source data copies are involved.
        source = product == 'sources'
        predicate = "aggregation_level='source'" if source else "aggregation_level<>'source'"
        return "(SELECT *,gas pollutant,quantity quantity_native,'VNM' country_code,year(period_start) year_label," + \
            "CASE WHEN date_diff('month',period_start,period_end)=1 THEN 'month' ELSE 'year' END period_type," + \
            "CASE WHEN source_type='point-source' THEN 'point_unmapped' ELSE 'unallocated' END geographic_mapping_status " + \
            "FROM " + self.history.pinned(context,'emission') + " WHERE " + predicate + ")"

    @staticmethod
    def _filter(context):
        return 'true'

    def catalog(self):
        release = self._release(None)
        aggregate = self._table('aggregate', release)
        sources = self._table('sources', release)
        where = self._filter(release)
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
        table = self._table('aggregate', release)
        where = (self._filter(release) + " AND country_code='VNM' AND pollutant=" +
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
        table = self._table('sources', release)
        filters = [self._filter(release), 'pollutant=' + literal(pollutant),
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
        # Historical extracts do not provide source positions; never infer them
        # from another year, even if a malformed row contains coordinates.
        if year < 2026 or source_type != 'point-source':
            for row in rows:
                row['latitude'] = row['longitude'] = None
        return dict(release_id=release['release_id'], pollutant=pollutant, year=year, source_type=source_type,
                    unit=summary['unit'], records=summary['records'], maximum=summary['maximum'],
                    partial_records=summary['partial_records'], page=page, page_size=page_size, rows=rows)

    @classmethod
    def annotate_provinces(cls, result, geography):
        """Apply the same exact, unambiguous province validation as Live."""
        for row in result['rows']:
            row.update(province_code=None, province_name=None, boundary_version=None)
            if result['source_type'] != 'point-source':
                row['province_status'] = 'aggregate'
            elif result['year'] < 2026:
                row['province_status'] = 'historical_position_unavailable'
            elif not cls._point(row):
                row['province_status'] = 'invalid_coordinates'
            elif geography is None:
                row['province_status'] = 'boundary_unavailable'
            else:
                validation = geography.validate(row['latitude'], row['longitude'])
                row.update(province_code=validation['province_code'], province_name=validation['province_name'],
                           boundary_version=validation['boundary_version'],
                           province_status=validation['spatial_validation_status'])
        return result

    @staticmethod
    def _point(row):
        lat, lon = row.get('latitude'), row.get('longitude')
        return (isinstance(lat, (int, float)) and not isinstance(lat, bool) and isfinite(lat) and -90 <= lat <= 90
                and isinstance(lon, (int, float)) and not isinstance(lon, bool) and isfinite(lon) and -180 <= lon <= 180)

    @staticmethod
    def _distance_km(lat1, lon1, lat2, lon2):
        dlat, dlon = radians(lat2-lat1), radians(lon2-lon1)
        sin2 = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
        return 6371.0088 * 2 * asin(sqrt(min(1.0, sin2)))

    def _public_point_rows(self, release, year, pollutant, sector=None, bounds=None, limit=5000):
        # Coordinates first enter the Climate TRACE extracts in the 2026 source
        # scope. Older emission values must not inherit those positions.
        table = self._table('sources', release)
        filters = [self._filter(release), "source_type='point-source'",
                   'year_label=' + str(int(year)), 'pollutant=' + literal(pollutant)]
        if sector:
            filters.append('sector=' + literal(sector))
        summary = self.client.query('SELECT count(*) records,count(DISTINCT source_id) sources,'
            'count(DISTINCT dataset_id) datasets,count(DISTINCT unit) units,min(unit) unit,'
            'count_if(unit IS NULL) unknown_units,count_if(latitude IS NULL OR longitude IS NULL) without_position '
            'FROM '+table+' WHERE '+' AND '.join(filters))[0]
        if (summary['records'] != summary['sources'] or summary['datasets'] > 1 or summary['units'] > 1
                or (summary['units'] and summary['unknown_units'])):
            raise DataSourceUnavailable('Ambiguous public emission source scope')
        positioned = filters + ['latitude IS NOT NULL', 'longitude IS NOT NULL']
        if bounds:
            south, west, north, east = bounds
            positioned += [f'latitude BETWEEN {south:.8f} AND {north:.8f}',
                           f'longitude BETWEEN {west:.8f} AND {east:.8f}']
        rows = self.client.query(
            'SELECT source_id,sector,subsector,quantity_native quantity,unit,unit_status,period_status,'
            'latitude,longitude,geographic_mapping_status FROM ' + table + ' WHERE ' + ' AND '.join(positioned) +
            ' ORDER BY source_id LIMIT ' + str(int(limit)+1))
        if len(rows) > limit:
            raise ValueError('Too many emission sources for this scope; narrow the filters')
        return [row for row in rows if self._point(row)], summary['records'], summary['without_position']

    def public_province_sources(self, province_code, year, pollutant, sector, geography, limit=5000):
        release = self._release(None)
        geometry = geography.shapes.get(province_code)
        if geometry is None:
            raise ValueError('Unknown province code')
        minx, miny, maxx, maxy = geometry.bounds
        rows, national_records, no_position = self._public_point_rows(release, year, pollutant, sector,
                                       (miny, minx, maxy, maxx), limit)
        from shapely.geometry import Point
        selected = [row for row in rows if geometry.covers(Point(row['longitude'], row['latitude']))]
        for row in selected:
            row['quantity'] = row['quantity'] if row.get('unit_status') == 'source_declared' and row.get('unit') else None
            row['location_recorded_from_year'] = 2026
        return dict(release_id=release['release_id'], province_code=province_code, year=year,
                    pollutant=pollutant, sector=sector, records=len(selected),
                    records_without_position_national=no_position, national_records=national_records,
                    position_coverage='per_observation',
                    note='Chỉ lọc source point có vị trí trong kỳ từ 2026 và nằm trong polygon tỉnh. Đây là vị trí theo nguồn, không chứng minh cơ sở đang hoạt động hoặc gây AQI. Unit chỉ hiển thị khi được nguồn khai báo; dữ liệu vùng tổng hợp không tham gia.',
                    rows=selected)

    def public_nearby_sources(self, latitude, longitude, radius_km, year, pollutant, sector=None, limit=5000):
        release = self._release(None)
        lat_delta = radius_km / 110.574
        cos_lat = max(0.01, abs(cos(radians(latitude))))
        lon_delta = min(180, radius_km / (111.320 * cos_lat))
        bounds = (max(-90, latitude-lat_delta), max(-180, longitude-lon_delta),
                  min(90, latitude+lat_delta), min(180, longitude+lon_delta))
        rows, national_records, no_position = self._public_point_rows(release, year, pollutant, sector, bounds, limit)
        matched = []
        for row in rows:
            distance = self._distance_km(latitude, longitude, row['latitude'], row['longitude'])
            if distance <= radius_km:
                row['distance_km'] = round(distance, 2)
                row['quantity'] = row['quantity'] if row.get('unit_status') == 'source_declared' and row.get('unit') else None
                row['location_recorded_from_year'] = 2026
                matched.append(row)
        matched.sort(key=lambda row: (row['distance_km'], row['source_id']))
        return dict(release_id=release['release_id'], year=year, pollutant=pollutant,
                    latitude=latitude, longitude=longitude, radius_km=radius_km,
                    records=len(matched), national_records=national_records, records_without_position_national=no_position,
                    position_coverage='per_observation', rows=matched,
                    note='Khoảng cách hình học tới tọa độ nguồn được ghi nhận trong scope từ 2026; không chứng minh hoạt động hiện tại hay quan hệ nhân quả với AQI. Unit chỉ hiển thị khi được nguồn khai báo.')
