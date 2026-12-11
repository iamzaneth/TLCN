"""Exercise the real serving code against isolated Iceberg checkpoints.

This benchmark uses fixture authorization only. It must never be deployed.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlencode
import json
import re
import time

from benchmark_dashboard import FACTS, SCALES, fixture_history, percentiles, TrinoClient, HistoryRepository

from fastapi.testclient import TestClient
from app.api.auth import current_profile
from app.core.config import Settings
from app.main import create_app
from app.repositories.dashboard import DASHBOARD_DIMENSIONS, DashboardRepository
from app.services.expert_cache import ExpertAnalysisService

traces = ContextVar('benchmark_trino_traces', default=None)
STATS = ('planningTimeMillis', 'elapsedTimeMillis', 'cpuTimeMillis', 'processedRows',
         'processedBytes', 'physicalInputBytes', 'peakMemoryBytes', 'totalSplits')


class MeasuredClient(TrinoClient):
    def _execute(self, sql):
        before = time.perf_counter()
        rows = super()._execute(sql)
        entries = traces.get()
        if entries is not None:
            entries.append(dict(ms=(time.perf_counter() - before) * 1000, rows=len(rows),
                                query_id=self.last_query_id,
                                tables=sorted(set(re.findall(r'iceberg\.\w+\.\w+', sql))),
                                **{key: self.last_stats.get(key) for key in STATS}))
        return rows


def make_app(client, canonical, state, years):
    history = fixture_history(client, canonical, state, years)
    series = client._execute(f"""
        SELECT s.series_id,s.source_system,s.method_version,s.applicability_profile,l.province_id
        FROM {history.pinned(canonical, 'series')} s
        JOIN {history.pinned(canonical, 'location')} l ON s.location_id=l.location_id
        WHERE s.location_grain='province'
    """)
    materialized = {'series': {
        row['series_id']: [row['source_system'], row['method_version'], row['applicability_profile'], row['province_id']]
        for row in series
    }}
    for name in ('fact_aqi_hourly', 'fact_aqi_daily', 'fact_aqi_period'):
        at = FACTS[name][0]
        period = name == 'fact_aqi_period'
        grains = ('monthly', 'yearly') if period else ('hourly',) if name.endswith('hourly') else ('daily',)
        grouped = {grain: {} for grain in grains}
        grain_columns = ',period_grain, max(period_end) period_end' if period else ''
        result = client._execute(f'SELECT series_id, min({at}) lo, max({at}) hi{grain_columns} FROM {history.tables[name]} '
                                 + ('GROUP BY series_id, period_grain' if period else 'GROUP BY series_id'))
        for row in result:
            sid = row.pop('series_id')
            grain = row.pop('period_grain', grains[0])
            if sid in materialized['series']:
                grouped[grain][sid] = row
        materialized[name.replace('fact_', '')] = {
            'snapshots': [history.context['snapshots']['nessie.aq_gold.' + name],
                          *(canonical['snapshots']['nessie.aq_gold.' + key] for key in DASHBOARD_DIMENSIONS)],
            'rows': grouped,
        }
    history.context['dashboard_bounds'] = materialized
    repo = DashboardRepository(client)
    repo.history = history
    app = create_app(settings=replace(Settings.from_env(), live_database_url=''), dashboard_repository=repo)
    app.state.gold_repository = history
    app.state.expert_analysis = ExpertAnalysisService(app.state.dashboard_service, history)
    app.dependency_overrides[current_profile] = lambda: {'id': 'benchmark', 'role': 'admin'}

    @app.middleware('http')
    async def trace(request, call_next):
        entries = []
        reset = traces.set(entries)
        try:
            response = await call_next(request)
            response.headers['X-Benchmark-Queries'] = json.dumps(entries, separators=(',', ':'))
            return response
        finally:
            traces.reset(reset)

    return app, repo


def workloads(client, app, repo, only):
    api = TestClient(app)
    table_path = '/api/history/series?source_system=cams&location_grain=province&start=2025-02-01&end=2025-03-01&limit=50'
    cursor = ''
    if not only or 'table_next' in only:
        cursor = api.get(table_path).raise_for_status().json()['next_cursor']
        assert cursor
    endpoints = {
        'default_dashboard': ('GET', '/api/dashboard', None),
        'latest_map': ('GET', '/api/dashboard?view=snapshot', None),
        'hourly_day': ('GET', '/api/dashboard?resolution=hourly&start=2025-02-01&end=2025-02-01', None),
        'daily_month': ('GET', '/api/dashboard?resolution=daily&start=2025-02-01&end=2025-02-28', None),
        'monthly_year': ('GET', '/api/dashboard?resolution=monthly&start=2025-01-01&end=2025-12-31', None),
        'national_overview': ('GET', '/api/dashboard?resolution=yearly&start=2025-01-01&end=2025-12-31', None),
        'full_history_overview': ('GET', f'/api/dashboard?resolution=yearly&start={2026-int(repo.history.fixture_id.split("-")[-1])}-01-01&end=2025-12-31', None),
        'selected_province': ('GET', '/api/dashboard?resolution=daily&start=2025-02-01&end=2025-02-28&province_code=01', None),
        'metric_change': ('GET', '/api/dashboard?resolution=daily&start=2025-02-01&end=2025-02-28&province_code=01&metric=pm25', None),
        'expert': ('POST', '/api/expert/analysis?view=series', dict(source='cams', locations=['01','79'], metrics=['aqi','pm25'],
                   start='2025-01-01', end='2025-12-31', timeline_id=repo.history.fixture_id)),
        'expert_full_history': ('POST', '/api/expert/analysis?view=full', dict(source='cams', locations=['01','79'], metrics=['aqi','pm25'],
                    start=f'{2026-int(repo.history.fixture_id.split("-")[-1])}-01-01', end='2025-12-31', timeline_id=repo.history.fixture_id)),
        'table': ('GET', table_path, None),
        'table_next': ('GET', table_path + '&cursor=' + cursor, None),
        'stream_csv': ('GET', '/api/history/series/export?source_system=cams&location_grain=province&start=2025-01-01&end=2026-01-01', None),
    }
    if not only or 'pinned_series' in only:
        series = repo.history.context['dashboard_bounds']['series']
        series_id, (source, method, profile, province) = next(
            (sid, entry) for sid, entry in sorted(series.items()) if entry[0] == 'cams' and entry[3] == '01'
        )
        selection = urlencode(dict(source=source, series_id=series_id, method_version=method,
                                   applicability_profile=profile, compatibility_id=series_id,
                                   timeline_id=repo.history.fixture_id, province_code=province,
                                   resolution='daily', start='2025-02-01', end='2025-02-28',
                                   metric=['pm25', 't2m']), doseq=True)
        endpoints['pinned_series'] = ('GET', '/api/dashboard?' + selection, None)
    if only:
        missing = only - endpoints.keys()
        if missing:
            raise ValueError(f'Unknown workload: {sorted(missing)}')
        endpoints = {key: value for key, value in endpoints.items() if key in only}
    service = app.state.expert_analysis
    caches = (client.cache, repo.cache, repo.payloads, repo.catalogs, service.core,
              service.payloads, service.correlations, service.compressed, app.state.dashboard_http.validators,
              app.state.dashboard_http.compressed)
    def clear():
        for item in caches:
            item.clear()

    def measure(name):
        method, path, body = endpoints[name]
        before = time.perf_counter()
        result = api.request(method, path, json=body)
        elapsed = (time.perf_counter() - before) * 1000
        if result.status_code >= 500:
            return dict(ms=elapsed, status=result.status_code, detail=result.text[:250],
                        trino=json.loads(result.headers.get('x-benchmark-queries', '[]')))
        result.raise_for_status()
        if name in ('table', 'table_next'):
            assert result.json()['publication_id'] == repo.history.fixture_id
        if name == 'pinned_series':
            data = result.json()
            assert data['metadata']['publishedTimelineId'] == repo.history.fixture_id
            assert data['dashboardTrendRecords'] and all(
                row['provinceCode'] == '01' for row in data['dashboardTrendRecords']
            )
        if name == 'stream_csv':
            assert result.text.splitlines()[1].split(',', 1)[0] == repo.history.fixture_id
        return dict(ms=elapsed, decoded_bytes=len(result.content),
                    transferred_bytes=int(result.headers.get('content-length', '0')) or None,
                    server_timing=result.headers.get('server-timing'), trino=json.loads(result.headers['x-benchmark-queries']))

    return endpoints, clear, measure


def benchmark(client, app, repo, output, samples, concurrency, concurrent_batches, resume, only):
    endpoints, clear, measure = workloads(client, app, repo, only)
    results = json.loads(output.read_text()) if resume and output.exists() else {}
    for name in endpoints:
        if name in results:
            continue
        cold = []
        for _ in range(samples):
            clear()
            cold.append(measure(name))
        warm = [measure(name) for _ in range(samples)]
        batches = dict(cold=cold, warm=warm)
        if name != 'stream_csv':
            concurrent = []
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                for _ in range(concurrent_batches):
                    clear()
                    concurrent.extend(pool.map(lambda _: measure(name), range(concurrency)))
            batches['concurrent'] = concurrent
        completed = {key: [row for row in data if 'status' not in row] for key, data in batches.items()}
        results[name] = dict(**batches, latency={key: percentiles(data) if data else {} for key, data in completed.items()},
                             failures={key: len(batches[key]) - len(data) for key, data in completed.items()},
                             cache={**repo.payloads.diagnostics(), 'trino': client.cache.diagnostics()})
        print(repo.history.fixture_id, name, results[name]['latency'], flush=True)
        output.write_text(json.dumps(results, indent=2))


def paired_cold(client, canonical, state, years, output, samples, resume, only):
    cases = {year: workloads(client, *make_app(client, canonical, state, year), only) for year in years}
    results = json.loads(output.read_text()) if resume and output.exists() else {}
    for name in cases[years[0]][0]:
        if name in results:
            continue
        observations = {year: [] for year in years}
        for index in range(samples):
            for year in years[::(-1 if index % 2 else 1)]:
                _, clear, measure = cases[year]
                clear()
                observations[year].append(measure(name))
        entries = results[name] = {}
        for year, rows in observations.items():
            good = [row for row in rows if 'status' not in row]
            entries[year] = dict(cold=rows, latency=percentiles(good) if good else {},
                                 failures=len(rows) - len(good))
        print(name, {year: entry['latency'] for year, entry in entries.items()}, flush=True)
        output.write_text(json.dumps(results, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoints', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--samples', type=int, default=10)
    parser.add_argument('--concurrency', type=int, default=3)
    parser.add_argument('--concurrent-batches', type=int, default=7)
    parser.add_argument('--only', help='Comma-separated workload names for a targeted rerun')
    parser.add_argument('--paired-cold', action='store_true',
                        help='Alternate the scale order within each cold workload for matched comparisons')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--uri', default='http://127.0.0.1:8083')
    parser.add_argument('--years', type=int, choices=SCALES, nargs='+', default=SCALES)
    parser.add_argument('--serve', type=int, help='Serve the fixtures on a loopback port for browser profiling')
    parser.add_argument('--frontend', type=Path, help='Production frontend bundle to serve with --serve')
    args = parser.parse_args()
    only = set(args.only.split(',')) if args.only else None
    if min(args.samples, args.concurrency, args.concurrent_batches) < 1:
        parser.error('Samples and concurrency must be positive')
    if not args.output and not args.serve:
        parser.error('--output is required')
    state = json.loads(args.checkpoints.read_text())
    if not re.fullmatch(r'iceberg\.perf_dashboard_[a-z0-9_]+', state['schema']):
        parser.error('Benchmark schema required')
    client = MeasuredClient(args.uri, timeout=300)
    canonical = HistoryRepository(client).resolve(state['publication'])
    if args.serve:
        import uvicorn
        from fastapi import FastAPI
        from fastapi.responses import FileResponse
        from fastapi.staticfiles import StaticFiles

        if not args.frontend or not (args.frontend / 'index.html').is_file():
            parser.error('--serve requires a built --frontend directory')
        app = FastAPI()
        apps = {str(year): make_app(client, canonical, state, year)[0] for year in args.years}

        async def api(scope, receive, send):
            from fastapi.responses import PlainTextResponse

            path = scope['path']
            if path not in {'/api/dashboard', '/api/admin/dashboard', '/api/history/series', '/api/history/series/export',
                            '/api/expert/analysis', '/api/expert/catalog'}:
                await PlainTextResponse('Outside the benchmark API', status_code=404)(scope, receive, send)
                return
            headers = dict(scope['headers'])
            year = headers.get(b'x-benchmark-scale', str(args.years[0]).encode()).decode()
            target = apps.get(year)
            if target is None:
                await PlainTextResponse('Unknown benchmark scale', status_code=400)(scope, receive, send)
            else:
                # This benchmark dispatches the unmodified /api path.
                await target(dict(scope, root_path=''), receive, send)

        app.mount('/api', api)
        app.mount('/assets', StaticFiles(directory=args.frontend / 'assets'))
        if (args.frontend / 'data').is_dir():
            app.mount('/data', StaticFiles(directory=args.frontend / 'data'))

        @app.get('/{path:path}')
        def index(path: str):
            return FileResponse(args.frontend / 'index.html')

        uvicorn.run(app, host='127.0.0.1', port=args.serve)
        return
    if args.paired_cold:
        paired_cold(client, canonical, state, args.years, args.output, args.samples, args.resume, only)
        return
    for year in args.years:
        app, repo = make_app(client, canonical, state, year)
        output = args.output.with_name(f'{args.output.stem}-{year}.json')
        benchmark(client, app, repo, output, args.samples, args.concurrency, args.concurrent_batches, args.resume, only)


if __name__ == '__main__':
    main()
