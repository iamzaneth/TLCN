import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.core.config import Settings
from app.main import create_app
from app.repositories.base import DataSourceUnavailable
from app.repositories.gold.emissions import EmissionsRepository
from app.services.live.geography import ProvinceValidator
from shapely.geometry import Polygon


def row(period, value, level='totals', sector=None, unit=None, status='actual', subsector=None):
    return dict(dataset_id='dataset', period_start=period, period_end=period, period_status=status,
                aggregation_level=level, sector=sector, subsector=subsector, quantity_native=value, unit=unit)


class Client:
    def __init__(self, rows):
        self.rows = rows
        self.queries = []

    def query(self, sql):
        self.queries.append(sql)
        return self.rows


def repository(rows):
    client = Client(rows)
    from types import SimpleNamespace
    serving = SimpleNamespace(client=client,
        resolve=lambda publication_id=None: dict(publication_id='r',snapshots={}),
        pinned=lambda context,name:'iceberg.aq_silver.emission FOR VERSION AS OF 123')
    return EmissionsRepository(serving), client


class AdminEmissionTests(unittest.TestCase):
    def test_province_validation_uses_exact_geometry_and_does_not_guess(self):
        geo = object.__new__(ProvinceValidator)
        geo.version = 'test-boundaries'
        geo.names = {'01': 'Tỉnh A', '02': 'Tỉnh B'}
        geo.codes_by_name = {}
        geo.shapes = {'01': Polygon([(0, 0), (1, 0), (1, 1), (0, 1)]),
                      '02': Polygon([(1, 0), (2, 0), (2, 1), (1, 1)])}
        rows = [dict(latitude=0.5, longitude=0.5), dict(latitude=0.5, longitude=1),
                dict(latitude=0.5, longitude=3), dict(latitude=None, longitude=None)]
        result = EmissionsRepository.annotate_provinces(dict(year=2026, source_type='point-source', rows=rows), geo)
        self.assertEqual([(r['province_status'], r['province_name']) for r in result['rows']],
                         [('assigned', 'Tỉnh A'), ('ambiguous', None), ('out_of_coverage', None), ('invalid_coordinates', None)])
        self.assertEqual(rows[0]['boundary_version'], 'test-boundaries')
        EmissionsRepository.annotate_provinces(dict(year=2025, source_type='point-source', rows=rows), geo)
        self.assertTrue(all(r['province_status'] == 'historical_position_unavailable' and r['province_name'] is None for r in rows))
        EmissionsRepository.annotate_provinces(dict(year=2026, source_type='gadm-aggregation', rows=rows), geo)
        self.assertTrue(all(r['province_status'] == 'aggregate' and r['province_name'] is None for r in rows))

    def test_hierarchy_levels_are_never_added_to_country_total(self):
        repo, client = repository([row('2026-01-01', 100), row('2026-02-01', 200),
                                   row('2026-01-01', 60, 'sectors', 'power'),
                                   row('2026-02-01', 120, 'sectors', 'power')])
        result = repo.overview('co2', 'month', 2026)
        self.assertEqual(result['total'], 300)
        self.assertEqual(result['sectors'][0]['quantity'], 180)
        self.assertIsNone(result['unit'])
        self.assertEqual(result['periods'], 2)
        self.assertIn('FOR VERSION AS OF 123', client.queries[0])
        self.assertIn("country_code='VNM'", client.queries[0])

    def test_comparison_aligns_reported_months_and_preserves_zero(self):
        repo, _ = repository([row('2025-01-01', 100), row('2025-02-01', 10000),
                              row('2025-03-01', 50), row('2026-01-01', 0), row('2026-03-01', 300)])
        result = repo.overview('co2', 'month', 2026)
        self.assertEqual(result['previous_total'], 150)
        self.assertEqual(result['change_percent'], 100)
        self.assertEqual(result['trend'][0]['quantity'], 0)
        self.assertEqual(result['periods'], 2)

    def test_missing_prior_month_and_partial_data_do_not_create_change(self):
        for rows in ([row('2025-01-01', 10), row('2026-01-01', 20), row('2026-02-01', 20)],
                     [row('2025-01-01', 10), row('2026-01-01', 20, status='partial')]):
            repo, _ = repository(rows)
            self.assertIsNone(repo.overview('co2', 'month', 2026)['change_percent'])

    def test_duplicate_grain_or_mixed_units_are_rejected(self):
        for rows in ([row('2026-01-01', 10), row('2026-01-01', 20)],
                     [row('2026-01-01', 10), row('2026-02-01', 20, unit='t')]):
            repo, _ = repository(rows)
            with self.assertRaises(DataSourceUnavailable):
                repo.overview('co2', 'month', 2026)

    def test_empty_is_not_zero_and_unavailable_year_is_empty(self):
        repo, _ = repository([row('2025-01-01', 0)])
        self.assertIsNone(repo.overview('co2', 'month', 2026)['total'])
        self.assertEqual(repo.overview('co2', 'month', 2025)['total'], 0)

    def test_sources_keep_types_separate_and_hide_regional_centroids(self):
        repo, client = repository([])
        responses = [[dict(records=2, sources=2, datasets=1, units=0, unit=None, unknown_units=2,
                           partial_records=2, maximum=100)], []]
        client.query = lambda sql: (client.queries.append(sql), responses.pop(0))[1]
        result = repo.sources('co2', 2026, 'gadm-aggregation', search="12'%_", page=1)
        self.assertEqual(result['records'], 2)
        self.assertIn("source_type='gadm-aggregation'", client.queries[0])
        self.assertIn("CASE WHEN source_type='point-source' THEN latitude END", client.queries[1])
        self.assertIn('OFFSET 25', client.queries[1])
        self.assertTrue(client.queries[1].endswith('OFFSET 25 LIMIT 25'))
        self.assertIn("'12''%_'", client.queries[0])

    def test_api_bounds_and_public_route_separation(self):
        app = create_app(Settings())
        from app.api.auth import require_admin
        app.dependency_overrides[require_admin] = lambda: {"role": "admin", "is_active": True}
        with TestClient(app) as client:
            for query in ['pollutant=pm25', 'year=1', 'period_type=day', 'release_id=unsafe']:
                self.assertEqual(client.get('/api/admin/emissions/overview?' + query).status_code, 422)
            for query in ['page=-1', 'page_size=101', 'source_type=all', 'sector=x%27']:
                self.assertEqual(client.get('/api/admin/emissions/sources?' + query).status_code, 422)
            self.assertEqual(client.get('/api/user/emissions/sources').status_code, 404)
            with patch('app.api.routes.emissions.repository') as factory:
                factory.return_value.catalog.return_value = dict(release_id='r', periods=[], source_options=[], sectors=[])
                self.assertEqual(client.get('/api/admin/emissions/catalog').status_code, 200)
                factory.return_value.catalog.side_effect = DataSourceUnavailable('internal detail')
                response = client.get('/api/admin/emissions/catalog')
                self.assertEqual(response.status_code, 503)
                self.assertNotIn('internal detail', response.text)
