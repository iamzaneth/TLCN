from contextlib import contextmanager
from datetime import date
import base64
import csv
import io
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from app.api.auth import current_profile
from app.core.http_cache import ConditionalJSON
from app.main import create_app
from app.repositories.dashboard import DASHBOARD_DIMENSIONS, DashboardRepository
from app.repositories.gold.client import TrinoClient
from app.repositories.history import GOLD, SILVER, HistoryRepository
from app.repositories.history_presentation import HistoryPresentation
from app.services.temporal import DashboardQuery


class RecordingHistory(HistoryRepository):
    def __init__(self, results):
        self.sql = []
        self.results = iter(results)
        super().__init__(SimpleNamespace(query=self.query))

    def query(self, statement):
        self.sql.append(statement)
        return next(self.results)

    def resolve(self, publication_id=None):
        return {'publication_id': publication_id or 'current'}

    def pinned(self, context, name):
        return f"iceberg.aq_gold.{name} FOR VERSION AS OF 112"


def test_keyset_uses_timestamp_and_series_tie_break():
    rows = [{'period_start': '2025-01-01T00:00:00Z', 'series_id': sid} for sid in ('a', 'b', 'c')]
    history = RecordingHistory([rows, rows[2:]])
    filters = {'granularity': 'hourly', 'source_system': 'cams', 'limit': 2}
    first = history.history(**filters, publication_id='previous')
    assert first['next_cursor']
    second = history.history(**filters, cursor=first['next_cursor'])
    assert second['publication_id'] == 'previous'
    assert [row['series_id'] for row in second['rows']] == ['c']
    assert 'OFFSET' not in history.sql[1]
    assert 'f.series_id > \'b\'' in history.sql[1]
    assert 'f.hour_start_utc >= TIMESTAMP' in history.sql[1]
    with pytest.raises(ValueError):
        history.history(**(filters | {'source_system': 'waqi'}), cursor=first['next_cursor'])
    with pytest.raises(ValueError):
        history.history(**filters, publication_id='replacement', cursor=first['next_cursor'])


def test_calendar_cursor_preserves_date_key():
    rows = [{'period_start': f'2025-01-0{day}', 'series_id': 'a'} for day in (1, 2, 3)]
    history = RecordingHistory([rows[:2], rows[1:], rows[1:]])
    first = history.history(limit=1)
    page = json.loads(base64.urlsafe_b64decode(first['next_cursor'] + '=='))
    assert page['version'] == 2
    second = history.history(limit=1, cursor=first['next_cursor'])
    assert "f.local_date >= DATE '2025-01-01'" in history.sql[1]
    legacy = dict(offset=1, publication_id=page['publication_id'], filter_hash=page['filter_hash'])
    old_cursor = base64.urlsafe_b64encode(json.dumps(legacy).encode()).decode().rstrip('=')
    resumed = history.history(limit=1, cursor=old_cursor)
    assert resumed['rows'] == rows[1:2]
    assert resumed['next_cursor'] == second['next_cursor']
    assert 'OFFSET 1 LIMIT 2' in history.sql[2]


def test_materialized_bounds_are_scoped_and_require_the_expected_snapshot():
    repo = DashboardRepository(None)
    hist = RecordingHistory([[{'lo': '2006-01-01', 'hi': '2026-01-01'}]])
    repo.history = hist
    context = {
        'snapshots': {'nessie.aq_gold.fact_aqi_daily': 2, **{'nessie.aq_gold.' + name: 3 for name in DASHBOARD_DIMENSIONS}},
        'dashboard_bounds': {
            'series': {'a': ['cams', 'method', 'profile', '01'], 'b': ['cams', 'method', 'profile', '02']},
            'aqi_daily': {'snapshots': [2, 3, 3, 3, 3], 'rows': {'daily': {
                'a': {'lo': '2024-06-01', 'hi': '2025-08-01'},
                'b': {'lo': '2024-01-01', 'hi': '2026-01-01'},
            }}},
        },
    }
    query = DashboardQuery('daily', source='cams', province_codes=('01',), method_version='method')
    scoped = repo._bounds(context, query, 'aqi_daily', 'daily', 'local_date', [])
    assert scoped == {'lo': '2024-06-01', 'hi': '2025-08-01', 'period_end': None, 'shared_latest_slot': True}
    assert not hist.sql
    context['snapshots']['nessie.aq_gold.fact_aqi_daily'] = 4
    assert repo._bounds(context, query, 'aqi_daily', 'daily', 'local_date', ['true'])['lo'] == '2006-01-01'
    assert len(hist.sql) == 1


def test_compact_publication_source_metadata_matches_legacy_inputs():
    pins = {'nessie.aq_gold.' + name: 1 for name in GOLD} | {'nessie.aq_silver.' + name: 2 for name in SILVER}
    availability = {'scope': 'provider:waqi', 'source': 'waqi', 'status': 'ready'}
    old = {'publication_id': 'old', 'snapshots_json': json.dumps(pins), 'validation_json': '{}',
           'inputs_json': json.dumps({'provider:waqi': {'source_availability': {'source': 'waqi', 'status': 'ready'}}})}
    compact = old | {'publication_id': 'new', 'inputs_json': None,
                     'validation_json': json.dumps({'source_availability_v1': [availability]})}
    for row in [old, compact]:
        repo = HistoryRepository(SimpleNamespace(query=lambda query: [row]))
        assert repo.resolve(row['publication_id'])['source_availability'] == [availability]


def test_conditional_json_reuses_validator_and_compression():
    cache = ConditionalJSON()
    body = b'{"sample":"' + b'1' * 2000 + b'"}'
    first = cache.response(SimpleNamespace(headers={'accept-encoding': 'gzip'}), body)
    assert first.headers['content-encoding'] == 'gzip'
    conditional = cache.response(SimpleNamespace(headers={'if-none-match': first.headers['etag']}), body)
    assert conditional.status_code == 304
    identity = cache.response(SimpleNamespace(headers={'accept-encoding': 'gzip;q=0'}), body)
    assert identity.body == body
    assert 'content-encoding' not in identity.headers
    again = cache.response(SimpleNamespace(headers={'accept-encoding': 'gzip'}), body)
    assert again.body == first.body
    assert cache.compressed.diagnostics()['hits'] == 1


def test_export_streams_zero_and_missing_values_and_keeps_publication():
    class Fixture:
        client = SimpleNamespace(uri='http://127.0.0.1:8083', user='test')

        def resolve(self, publication):
            assert publication == 'old'
            return {'publication_id': publication}

        def history(self, metric, grain, start, end, *filters, **options):
            assert (metric, grain, start, end) == ('aqi', 'daily', date(2025, 1, 1), date(2025, 1, 4))
            assert options['context']['publication_id'] == 'old'

            @contextmanager
            def stream():
                yield iter([
                    {'name': '=literal', 'period_start': '2025-01-01', 'value': 0},
                    {'name': 'Hà Nội', 'period_start': '2025-01-02', 'value': None},
                ])
            return stream()

    app = create_app()
    app.state.gold_repository = Fixture()
    client = TestClient(app)
    path = '/api/history/series/export?start=2025-01-01&end=2025-01-04&publication_id=old'
    for accept_encoding, encoding in [('gzip', 'gzip'), ('gzip;q=0', None)]:
        response = client.get(path, headers={'Accept-Encoding': accept_encoding})
        assert response.status_code == 200
        assert response.headers.get('Content-Encoding') == encoding
        exported = list(csv.DictReader(io.StringIO(response.text)))
        assert [row['value'] for row in exported] == ['0', '']
        assert exported[0]['name'] == "'=literal"
        assert {row['publication_id'] for row in exported} == {'old'}


def test_provider_fallback_cursor_pins_publication_and_paginates_overall_rows():
    presentation = HistoryPresentation(None)
    first_row = {
        'series_id': 'provider', 'period_start': '2025-02-01',
        'value': 27, 'source_system': 'waqi', 'aqi_origin': 'provider_native', 'method_version': 'aqi-v1',
    }
    second_row = first_row | {'period_start': '2025-02-02', 'value': 29}
    history = RecordingHistory([[], [first_row, second_row], [second_row]])
    presentation.history = history
    first = presentation.read(resolution='daily', pollutant='component', source='waqi',
                              timeline_id='old', limit=1, provider=True)
    assert first['next_cursor'].startswith('overall.component.')
    second = presentation.read(resolution='daily', pollutant='component', source='waqi',
                               cursor=first['next_cursor'], limit=1, provider=True)
    assert second['published_timeline_id'] == 'old'
    assert [row['provider_aqi'] for row in first['rows'] + second['rows']] == [27, 29]
    assert all(row['value'] is None for row in first['rows'] + second['rows'])
    assert second['next_cursor'] is None
    assert 'f.local_date >= DATE' in history.sql[-1]


def test_admin_conditional_request_checks_current_role_first():
    app = create_app()
    client = TestClient(app)
    app.dependency_overrides[current_profile] = lambda: {'id': 'user', 'role': 'user'}
    assert client.get('/api/admin/dashboard', headers={'If-None-Match': '*'}).status_code == 403
    app.dependency_overrides.clear()
    assert client.get('/api/admin/dashboard', headers={'If-None-Match': '*'}).status_code == 401


def test_trino_stream_cancels_unconsumed_statement(monkeypatch):
    from app.repositories.gold import client

    methods = []
    def open_statement(request, timeout):
        methods.append(request.get_method())
        body = {'columns': [{'name': 'value'}], 'data': [[0], [None]],
                'nextUri': 'http://127.0.0.1:8083/v1/statement/query/next'}
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setattr(client, 'urlopen', open_statement)
    trino = TrinoClient('http://127.0.0.1:8083')
    with trino.stream('SELECT 0') as stream:
        assert next(stream) == {'value': 0}
    assert methods == ['POST', 'DELETE']
