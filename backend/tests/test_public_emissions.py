from app.repositories.gold.emissions import EmissionsRepository
from shapely.geometry import Polygon


class Client:
    def __init__(self, rows):
        self.rows = rows
        self.queries = []

    def query(self, sql):
        self.queries.append(sql)
        return [{'records': 3, 'sources': 3, 'datasets': 1, 'units': 0, 'unit': None,
                 'unknown_units': 3, 'without_position': 1}] if 'count_if(latitude IS NULL' in sql else self.rows


class Serving:
    def __init__(self, rows):
        self.client = Client(rows)

    def resolve(self, release_id=None):
        return {'publication_id': 'release-1', 'snapshots': {'nessie.aq_silver.emission': 7}}

    def pinned(self, context, name):
        return 'iceberg.aq_silver.emission FOR VERSION AS OF 7'

    def release_filter(self, release, alias=''):
        return (alias + '.' if alias else '') + "release_id='release-1'"


def point(source_id, lat, lon, unit_status='unverified'):
    return dict(source_id=source_id, sector='power', subsector='electricity', quantity=12.0,
                unit=None, unit_status=unit_status, period_status='actual', latitude=lat,
                longitude=lon, geographic_mapping_status='point_unmapped')


def test_province_sources_use_exact_polygon_and_hide_unknown_units():
    serving = Serving([point('inside', 10.5, 106.5), point('outside', 11.5, 107.5)])
    repository = EmissionsRepository(serving)
    geography = type('Geography', (), {'shapes': {'79': Polygon([(106,10),(107,10),(107,11),(106,11)])}})()
    result = repository.public_province_sources('79', 2026, 'pm2_5', None, geography)
    assert result['records'] == 1
    assert result['rows'][0]['source_id'] == 'inside'
    assert result['rows'][0]['quantity'] is None
    assert result['records_without_position_national'] == 1
    assert result['rows'][0]['location_recorded_from_year'] == 2026


def test_haversine_distance_is_in_kilometres():
    distance = EmissionsRepository._distance_km(0, 0, 0, 0.1)
    assert 11.0 < distance < 11.2


def test_spatial_queries_exclude_null_coordinates_and_retain_position_provenance():
    serving = Serving([point('near', 10.5, 106.5)])
    repository = EmissionsRepository(serving)
    rows, total, missing = repository._public_point_rows(
        {'release_id': 'release-1', 'snapshots': {'fact_emission_source_native': 7}},
        2026, 'pm2_5', bounds=(10, 106, 11, 107))
    assert len(rows) == 1 and total == 3 and missing == 1
    assert "latitude IS NOT NULL" in serving.client.queries[1]
    assert "year_label=2026" in serving.client.queries[0]
