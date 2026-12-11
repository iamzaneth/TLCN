"""Repeatable Iceberg benchmark using a private schema and snapshot checkpoints."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import math
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from app.repositories.gold.client import TrinoClient
from app.repositories.history import HistoryRepository, VERIFIED_METRIC_FACTS
from app.repositories.sql import literal

SCALES = (2, 5, 10, 20)
FACTS = {
    'fact_aqi_hourly': ('hour_start_utc', ('hour_start_utc',), 'month'),
    'fact_aqi_daily': ('local_date', ('local_date',), 'month'),
    'fact_aqi_period': ('period_start', ('period_start', 'period_end'), 'year'),
    **{name: ('period_start_utc', ('period_start_utc', 'period_end_utc'), 'month') for name in VERIFIED_METRIC_FACTS},
}

def write_checkpoint(checkpoint, state):
    next_file = checkpoint.with_suffix('.tmp')
    next_file.write_text(json.dumps(state, indent=2) + '\n')
    next_file.replace(checkpoint)


def bounds(column, kind, start, end):
    if kind.startswith('timestamp'):
        return f"{column} >= TIMESTAMP '{start} 00:00:00 Asia/Ho_Chi_Minh' AND {column} < TIMESTAMP '{end} 00:00:00 Asia/Ho_Chi_Minh'"
    return f"{column} >= DATE '{start}' AND {column} < DATE '{end}'"


def snapshot(client, table):
    return client._execute(f'SELECT snapshot_id FROM {table} ORDER BY committed_at DESC LIMIT 1')[0]['snapshot_id']


def import_grain_checkpoints(client, state, log, output):
    """Verify the Spark copy's record counts before reusing its physical pins."""
    from copy import deepcopy

    candidate = deepcopy(state)
    checkpoints = {}
    for line in log.read_text().splitlines():
        if line.startswith('AQ_GRAIN_CHECKPOINT '):
            entry = json.loads(line.split(' ', 1)[1])
            checkpoints[entry['years'], entry['fact']] = entry
    for years in SCALES:
        scale = candidate['scales'][str(years)]
        for fact in VERIFIED_METRIC_FACTS:
            entry = checkpoints[years, fact]
            if entry['table'] != fact + '_partitioned' or type(entry['snapshot']) is not int or entry['snapshot'] <= 0:
                raise ValueError(f'Invalid Spark checkpoint for {fact} at {years} years')
            counts = []
            for name, pin in ((fact, scale[fact]['snapshot']), (entry['table'], entry['snapshot'])):
                counts.append(client._execute(f"""SELECT summary['total-records'] AS records
                    FROM {state['schema']}."{name}$snapshots" WHERE snapshot_id = {pin}""")[0]['records'])
            if counts[0] != counts[1]:
                raise ValueError(f'Measurement count changed for {fact} at {years} years: {counts}')
            scale[fact] = {key: entry[key] for key in ('table', 'snapshot')} | {'records': counts[0]}
    write_checkpoint(output, candidate)


def build(client, schema, checkpoint, resume=False):
    qualified = 'iceberg.' + schema
    if resume:
        state = json.loads(checkpoint.read_text())
        if state['schema'] != qualified:
            raise ValueError('Checkpoint belongs to a different schema')
        source = HistoryRepository(client).resolve(state['publication'])
    else:
        if client._execute(f"SELECT schema_name FROM iceberg.information_schema.schemata WHERE schema_name = {literal(schema)}"):
            raise ValueError('Choose a fresh benchmark schema to avoid overwriting fixtures')
        source = HistoryRepository(client).resolve()
        client._execute(f'CREATE SCHEMA {qualified}')
        state = {'publication': source['publication_id'], 'schema': qualified, 'scales': {}, 'progress': {}}
        write_checkpoint(checkpoint, state)
    progress = state.setdefault('progress', {})
    for name, (column, temporal, partition) in FACTS.items():
        original = f'iceberg.aq_gold.{name}'
        pinned = f"{original} FOR VERSION AS OF {source['snapshots']['nessie.aq_gold.' + name]}"
        table = qualified + '.' + name
        metadata = qualified + '."' + name + '$snapshots"'
        fields = client._execute('SHOW COLUMNS FROM ' + original)
        kind = next(row['Type'] for row in fields if row['Column'] == column)
        done = progress.setdefault(name, {})
        for years in range(2, 21):
            if str(years) in done:
                entry = done[str(years)]
            elif years == 2 and name in state['scales'].get('2', {}):
                entry = state['scales']['2'][name]
            else:
                print(f'{years} years {name}', flush=True)
                if years == 2:
                    select = f"SELECT * FROM {pinned} WHERE {bounds(column, kind, '2024-01-01', '2026-01-01')}"
                    query = f"CREATE TABLE {table} WITH (format='PARQUET', partitioning=ARRAY['{partition}({column})']) AS {select}"
                else:
                    before = snapshot(client, metadata)
                    if before != done[str(years-1)]['snapshot']:
                        raise ValueError(f'Unexpected snapshot for {table}; inspect before resuming')
                    shift = years - 1
                    def clock(field):
                        return f"at_timezone({field}, 'Asia/Ho_Chi_Minh')" if kind.startswith('timestamp') else field
                    projected = ','.join(
                        f"date_add('year', -{shift}, {clock(row['Column'])})" if row['Column'] in temporal else row['Column']
                        for row in fields
                    )
                    seed = f"{table} FOR VERSION AS OF {done['2']['snapshot']}"
                    select = (f"SELECT {projected} FROM {seed} "
                              f"WHERE {bounds(column, kind, '2025-01-01', '2026-01-01')} "
                              f"AND month({clock(column)}) * 100 + day({clock(column)}) <> 229")
                    query = f'INSERT INTO {table} {select}'
                written = client._execute(query)
                entry = dict(snapshot=snapshot(client, metadata), written=written)
            done[str(years)] = entry
            if years in SCALES:
                state['scales'].setdefault(str(years), {})[name] = entry
            write_checkpoint(checkpoint, state)
    return state


class FixtureHistory(HistoryRepository):
    """Replace physical fact references while keeping the serving SQL intact."""
    def __init__(self, client, fixture_id, canonical, tables, pins):
        super().__init__(client)
        self.fixture_id = fixture_id
        self.tables = tables
        self.context = canonical | {'publication_id': fixture_id,
                                    'snapshots': canonical['snapshots'] | pins}

    def resolve(self, publication_id=None):
        if publication_id not in (None, self.fixture_id):
            raise ValueError('Benchmark publication mismatch')
        return self.context

    def pinned(self, context, name):
        # The inherited UNION and dimension subqueries call this method for
        # each physical table, including each branch of the unit gate.
        if name in self.tables:
            return self.tables[name]
        query = super().pinned(context, name)
        token = query.split()[0].split('.')[-1]
        return self.tables.get(token, query)


def fixture_history(client, canonical, state, years, layout=None):
    scale = state['scales'][str(years)]
    entries = {name: scale[name] for name in FACTS}
    if layout:
        entries.update(layout)
    tables = {name: f"{state['schema']}.{entry.get('table', name)} FOR VERSION AS OF {entry['snapshot']}"
              for name, entry in entries.items()}
    pins = {'nessie.aq_gold.' + name: entry['snapshot'] for name, entry in entries.items()}
    label = f'benchmark-{years}' + ('-grain' if layout else '')
    return FixtureHistory(client, label, canonical, tables, pins)


def workload(state, years, history):
    schema = state['schema']
    p = {name: f"{schema}.{entry.get('table', name)} FOR VERSION AS OF {entry['snapshot']}"
         for name, entry in state['scales'][str(years)].items()}
    timestamp = 'hour_start_utc'
    hour = bounds(timestamp, 'timestamp', '2025-02-01', '2025-02-02')
    day = bounds('local_date', 'date', '2025-02-01', '2025-03-01')
    metric = bounds('period_start_utc', 'timestamp', '2025-01-01', '2026-01-01')
    metrics = history.pinned(history.context, 'metric_period')
    monthly = f"FROM {metrics} WHERE granularity='monthly' AND {metric}"
    one_series = (f"(SELECT min(series_id) FROM {p['fact_aqi_period']} WHERE period_grain='monthly' "
                  "AND period_start=DATE '2025-02-01' AND value IS NOT NULL)")
    return {
        'latest_aqi_map': f"SELECT series_id,value FROM {p['fact_aqi_hourly']} WHERE {timestamp}=TIMESTAMP '2025-02-01 00:00:00 UTC'",
        'one_day_hourly': f"SELECT series_id,{timestamp},value FROM {p['fact_aqi_hourly']} WHERE {hour}",
        'one_month_daily': f"SELECT series_id,local_date,value FROM {p['fact_aqi_daily']} WHERE {day}",
        'one_year_monthly': f"SELECT series_id,period_start_utc,value,valid_samples {monthly} AND metric='pm25'",
        'selected_location': f"SELECT period_start_utc,value,valid_samples {monthly} AND metric='pm25' AND series_id={one_series}",
        'national_overview': f"SELECT period_start_utc,sum(sum_value)/nullif(sum(valid_samples),0) {monthly} AND metric='pm25' GROUP BY 1",
        'metric_change': f"SELECT series_id,period_start_utc,value {monthly} AND metric='t2m'",
        'expert_exact_input': f"SELECT series_id,metric,period_start_utc,value {monthly} AND metric IN ('pm25','t2m') AND series_id={one_series}",
        'table_first': f"SELECT series_id,{timestamp},value FROM {p['fact_aqi_hourly']} WHERE {hour} ORDER BY {timestamp},series_id LIMIT 51",
        'table_keyset': f"SELECT series_id,{timestamp},value FROM {p['fact_aqi_hourly']} WHERE {hour} AND {timestamp} >= TIMESTAMP '2025-02-01 09:00:00 UTC' ORDER BY {timestamp},series_id LIMIT 51",
        'large_export_input': f"SELECT series_id,local_date,value FROM {p['fact_aqi_daily']} WHERE local_date >= DATE '2025-01-01' AND local_date < DATE '2026-01-01' ORDER BY local_date,series_id",
        'full_history_overview': f"SELECT period_start,sum(sum_daily_aqi)/nullif(sum(valid_days),0) FROM {p['fact_aqi_period']} WHERE period_grain='yearly' AND value IS NOT NULL GROUP BY 1",
        'full_history_exact': f"SELECT series_id,local_date,value FROM {p['fact_aqi_daily']} WHERE series_id={one_series} ORDER BY local_date",
    }


def measure(uri, sql, cache=False):
    start = time.perf_counter()
    rows = uri.query(sql) if cache else uri._execute(sql)
    elapsed = (time.perf_counter() - start) * 1000
    return dict(ms=elapsed, rows=len(rows), json_bytes=len(json.dumps(rows, separators=(',', ':')).encode()),
                query_id=uri.last_query_id, trino=uri.last_stats)


def percentiles(samples):
    data = sorted(row['ms'] for row in samples)
    return {f'p{p}': round(data[math.ceil(len(data)*p/100)-1], 2) for p in (50, 95, 99)}


def grain_layout(client, state, out, samples):
    """Replay the three-table serving projection with calendar partition pruning."""
    canonical = HistoryRepository(client).resolve(state['publication'])
    layout = {}
    reference = fixture_history(client, canonical, state, 20)
    interval = bounds('period_start_utc', 'timestamp', '2025-01-01', '2026-01-01')
    calendar = "granularity IN ('monthly','yearly') AND " + interval
    for name in VERIFIED_METRIC_FACTS:
        target = name + '_grain'
        qualified = state['schema'] + '.' + target
        source = reference.pinned(reference.context, name)
        client._execute(
            f"CREATE TABLE IF NOT EXISTS {qualified} WITH (format='PARQUET', "
            "partitioning=ARRAY['month(period_start_utc)','granularity']) "
            # Provider IAQI can have no rows at calendar grains. Retain its
            # sparse native rows so the replay still has a real Iceberg pin.
            f"AS SELECT * FROM {source} WHERE {interval if name == 'fact_pollutant_iaqi' else calendar}"
        )
        metadata = state['schema'] + f'."{target}$snapshots"'
        layout[name] = {'snapshot': snapshot(client, metadata), 'table': target}
        candidate = f"{qualified} FOR VERSION AS OF {layout[name]['snapshot']}"
        for left_table, right_table in ((source, candidate), (candidate, source)):
            diff = client._execute(f'SELECT * FROM (SELECT * FROM {left_table} WHERE {calendar} '
                                   f'EXCEPT ALL SELECT * FROM {right_table} WHERE {calendar}) LIMIT 1')
            if diff:
                raise ValueError(f'Unequal fixture rows for {name}')
    results = {}
    for years in (2, 20):
        reference = fixture_history(client, canonical, state, years)
        candidate = fixture_history(client, canonical, state, years, layout)
        for name in ('one_year_monthly', 'selected_location', 'national_overview', 'metric_change', 'expert_exact_input'):
            checks = {'original': [], 'candidate': []}
            queries = [('original', workload(state, years, reference)[name]),
                       ('candidate', workload(state, years, candidate)[name])]
            for index in range(samples):
                for label, query in queries[::(-1 if index % 2 else 1)]:
                    checks[label].append(measure(client, query))
            results[f'{years}:{name}'] = {key: dict(latency=percentiles(rows), measurements=rows) for key, rows in checks.items()}
            out.write_text(json.dumps(results, indent=2))


def run(client, state, out, samples, concurrency):
    results = {}
    canonical = HistoryRepository(client).resolve(state['publication'])
    for years in SCALES:
        cases = results[years] = {}
        history = fixture_history(client, canonical, state, years)
        for name, sql in workload(state, years, history).items():
            print(f'{years} years {name}', flush=True)
            cold = [measure(client, sql) for _ in range(samples)]
            client.cache.clear()
            # First application result is an explicit miss.
            fill = measure(client, sql, True)
            warm = [measure(client, sql, True) for _ in range(samples)]
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                parallel = list(pool.map(lambda _: measure(client, sql), range(max(concurrency, samples))))
            cases[name] = dict(cold=cold, cache_fill=fill, warm=warm, concurrent=parallel,
                               latency={label: percentiles(items) for label, items in [('cold', cold), ('warm', warm), ('concurrent', parallel)]})
            out.write_text(json.dumps(results, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uri', default='http://127.0.0.1:8083')
    parser.add_argument('--schema', required=True)
    parser.add_argument('--checkpoints', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--layout-output', type=Path)
    parser.add_argument('--grain-build-log', type=Path, help='Import Spark grain checkpoint markers')
    parser.add_argument('--grain-checkpoints', type=Path, help='Destination for verified grain pins')
    parser.add_argument('--build', action='store_true')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--samples', type=int, default=20)
    parser.add_argument('--concurrency', type=int, default=4)
    args = parser.parse_args()
    if not re.fullmatch(r'perf_dashboard_[a-z0-9_]+', args.schema):
        parser.error('A dedicated schema prefixed perf_dashboard_ is required')
    if args.samples < 1 or args.concurrency < 1:
        parser.error('Sample and concurrency counts must be positive')
    if bool(args.grain_build_log) != bool(args.grain_checkpoints):
        parser.error('--grain-build-log and --grain-checkpoints must be supplied together')
    if args.grain_checkpoints and args.grain_checkpoints.resolve() == args.checkpoints.resolve():
        parser.error('Write grain checkpoints separately from the source pins')
    client = TrinoClient(args.uri, timeout=300)
    state = build(client, args.schema, args.checkpoints, args.resume) if args.build else json.loads(args.checkpoints.read_text())
    if state['schema'] != 'iceberg.' + args.schema:
        parser.error('Checkpoint schema does not match the requested benchmark schema')
    if args.output:
        run(client, state, args.output, args.samples, args.concurrency)
    if args.layout_output:
        grain_layout(client, state, args.layout_output, args.samples)
    if args.grain_build_log:
        import_grain_checkpoints(client, state, args.grain_build_log, args.grain_checkpoints)


if __name__ == '__main__':
    main()
