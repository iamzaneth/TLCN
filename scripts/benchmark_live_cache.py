"""Read-only cache benchmark using actual configured Supabase data, no provider calls."""
import argparse
import json
from concurrent.futures import wait
from dataclasses import replace
from pathlib import Path
from threading import Lock
from time import perf_counter
from unittest.mock import patch
from app.core.config import Settings
from app.repositories.live import LiveRepository, LiveUnavailable
from app.services.live.service import LiveService
import app.repositories.live as repository_module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('reports/live/cache-benchmark.json'))
    parser.add_argument('--cache-path', type=Path, default=Path('.local/benchmark-live-cache.json'))
    args = parser.parse_args()
    settings = replace(Settings.from_env(), live_cache_path=args.cache_path, live_revision_min_seconds=0)
    args.cache_path.unlink(missing_ok=True)  # benchmark-owned sanitized cache only
    repo = LiveRepository(settings)
    counters = dict(database_connections=0, sql_statements=0, storage_gets=0)
    guard = Lock()
    original_connect, original_get = repo.connect, repository_module.urlopen
    class Connection:
        def __init__(self, connection): self.connection = connection
        def __enter__(self): self.connection.__enter__(); return self
        def __exit__(self, *args): return self.connection.__exit__(*args)
        def transaction(self): return self.connection.transaction()
        def execute(self, *args, **kwargs):
            with guard: counters['sql_statements'] += 1
            return self.connection.execute(*args, **kwargs)
    def connect():
        with guard: counters['database_connections'] += 1
        return Connection(original_connect())
    def get(*a, **k):
        with guard: counters['storage_gets'] += 1
        return original_get(*a, **k)
    repo.connect = connect
    live = LiveService(repo, settings)
    results = {}
    stage_seconds = {}
    def timed(target, name, label):
        original = getattr(target, name)
        def wrapped(*a, **k):
            start = perf_counter()
            try: return original(*a, **k)
            finally:
                with guard: stage_seconds[label] = stage_seconds.get(label, 0) + perf_counter() - start
        setattr(target, name, wrapped)
    timed(repo, 'manifest_entry', 'manifest_thread_seconds')
    timed(repo, 'waqi_payload', 'waqi_payload_thread_seconds')
    timed(live.geography, 'validate', 'geography_thread_seconds')
    def drain():
        for _ in range(3):
            futures = [e.future for e in live.cache.entries.values() if e.future]
            if futures: wait(futures, timeout=60)
    def measure(name, action, finish=True):
        before = counters.copy(); start = perf_counter()
        data = action()
        serving = perf_counter() - start
        if finish: drain()
        results[name] = dict(response_seconds=round(serving, 6), completion_seconds=round(perf_counter()-start, 6),
            records=len(data) if isinstance(data, list) else bool(data), operations={k:counters[k]-before[k] for k in counters})
        return data
    with patch.object(repository_module, 'urlopen', get):
        data = measure('cold', live.locations)
        measure('warm', live.locations)
        measure('repeated_20', lambda: [live.locations() for _ in range(20)])
        measure('detail', lambda: live.detail(data[0].id))
        measure('unchanged_revision', lambda: (live.refresh(), live.locations())[1])
        with patch.object(repo, 'revision', side_effect=LiveUnavailable(code='database_connection_failed')):
            measure('cloud_outage', lambda: (live.refresh(), live.locations())[1])
        results['diagnostics'] = live.cache.diagnostics()
        restored = LiveService(LiveRepository(settings), settings)
        start = perf_counter()
        with patch.object(restored.repository, 'revision', side_effect=LiveUnavailable(code='database_connection_failed')):
            saved = restored.locations()
            results['persisted_restart'] = dict(response_seconds=round(perf_counter()-start, 6), records=len(saved))
            for entry in restored.cache.entries.values():
                if entry.future: entry.future.result(10)
        restored.cache.close()
    results['stage_timings'] = {k:round(v, 6) for k,v in stage_seconds.items()}
    live.cache.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=2))

if __name__ == '__main__': main()
