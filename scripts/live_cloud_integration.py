"""Real Supabase WAL/browser test using isolated copies of real provider observations.

No provider API call and no writes to public operational measurements. The script
creates a guarded tlcn_live_test_* schema, copies verified real rows, and publishes
an existing real API Ninjas run there. A separate API process serves that schema.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
import psycopg
from psycopg.rows import dict_row
from app.core.config import Settings
from app.repositories.live import connection_options

ROOT = Path(__file__).resolve().parents[1]
TABLES = ('collection_runs', 'waqi_stations', 'api_ninjas_locations', 'waqi_snapshots', 'api_ninjas_snapshots')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'stage', 'finalize', 'cleanup', 'serve', 'reset'))
    parser.add_argument('--context', type=Path, default=ROOT/'.local/live-integration/context.json')
    parser.add_argument('--port', type=int, default=8013)
    args = parser.parse_args()
    settings = Settings.from_env()
    options = connection_options(settings.live_database_url, 10)
    project = hashlib.sha256(options['host'].encode() + options['user'].encode()).hexdigest()
    options['options'] = '-c statement_timeout=20000 -c lock_timeout=3000'
    if args.action == 'prepare':
        if args.context.exists():
            raise SystemExit('Context already exists; clean up its isolated test schema first')
        schema = 'tlcn_live_test_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M') + '_' + uuid4().hex[:8]
        Settings(live_schema=schema)  # validates the identifier before SQL composition
        with psycopg.connect(**options, row_factory=dict_row) as conn:
            runs = conn.execute("SELECT run_id FROM public.collection_runs WHERE source='api_ninjas' AND status IN ('succeeded','partial') AND manifest_sha256 IS NOT NULL ORDER BY scheduled_hour_utc,attempt_number").fetchall()
            if len(runs) < 2:
                raise SystemExit('Requires two existing real eligible API Ninjas collections')
            old, new = str(runs[0]['run_id']), str(runs[-1]['run_id'])
            conn.execute(f'CREATE SCHEMA {schema}')
            for table in TABLES:
                conn.execute(f'CREATE TABLE {schema}.{table} (LIKE public.{table} INCLUDING ALL)')
                conn.execute(f'ALTER TABLE {schema}.{table} ENABLE ROW LEVEL SECURITY')
                conn.execute(f'REVOKE ALL ON {schema}.{table} FROM PUBLIC,anon,authenticated')
            conn.execute(f'INSERT INTO {schema}.collection_runs OVERRIDING SYSTEM VALUE SELECT * FROM public.collection_runs WHERE run_id<>%s', (new,))
            for table in ('waqi_stations','api_ninjas_locations','waqi_snapshots'):
                conn.execute(f'INSERT INTO {schema}.{table} OVERRIDING SYSTEM VALUE SELECT * FROM public.{table}')
            conn.execute(f'INSERT INTO {schema}.api_ninjas_snapshots OVERRIDING SYSTEM VALUE SELECT * FROM public.api_ninjas_snapshots WHERE collection_run_id<>%s', (new,))
            conn.commit()
            migration = (ROOT/'supabase/migrations/202611040001_live_notifications.sql').read_text()
            migration = migration.replace('public.', schema + '.').replace("schemaname='public'", "schemaname='" + schema + "'").replace('ON SCHEMA public ', 'ON SCHEMA ' + schema + ' ')
            conn.execute(migration)
            conn.commit()
        args.context.parent.mkdir(parents=True, exist_ok=True)
        args.context.parent.chmod(0o700)
        with os.fdopen(os.open(args.context, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600), 'w') as file:
            json.dump(dict(schema=schema, project=project, old_run=old, new_run=new), file)
        print(json.dumps(dict(schema=schema, stage='prepared', data='copies of actual provider snapshots; no public measurements written')))
        return
    context = json.loads(args.context.read_text())
    schema = context['schema']
    Settings(live_schema=schema)
    if not schema.startswith('tlcn_live_test_') or context['project'] != project:
        raise SystemExit('Refusing operation outside this explicitly isolated test context')
    if args.action == 'serve':
        os.environ['LIVE_SCHEMA'] = schema
        import uvicorn
        uvicorn.run('app.main:app', host='127.0.0.1', port=args.port, log_level='info', timeout_graceful_shutdown=5)
        return
    with psycopg.connect(**options, row_factory=dict_row) as conn:
        if args.action == 'reset':
            conn.execute(f'DELETE FROM {schema}.api_ninjas_snapshots WHERE collection_run_id=%s', (context['new_run'],))
            conn.execute(f'DELETE FROM {schema}.collection_runs WHERE run_id=%s', (context['new_run'],))
            conn.commit()
            print(json.dumps(dict(schema=schema, stage='reset_test_copies_only', public_measurements_written=0)))
        elif args.action == 'stage':
            # The values/payload hashes are real. Only collector state is staged in
            # the test copy, to prove that running runs cannot publish measurements.
            conn.execute(f"""INSERT INTO {schema}.collection_runs
                SELECT (jsonb_populate_record(NULL::{schema}.collection_runs,
                    to_jsonb(r)||jsonb_build_object('status','running','finished_at_utc',NULL))).*
                FROM public.collection_runs r WHERE run_id=%s""", (context['new_run'],))
            conn.execute(f'INSERT INTO {schema}.api_ninjas_snapshots OVERRIDING SYSTEM VALUE SELECT * FROM public.api_ninjas_snapshots WHERE collection_run_id=%s', (context['new_run'],))
            conn.commit()
            print(json.dumps(dict(schema=schema, stage='running', public_measurements_written=0)))
        elif args.action == 'finalize':
            conn.execute(f"""UPDATE {schema}.collection_runs t SET status=r.status,finished_at_utc=r.finished_at_utc
                FROM public.collection_runs r WHERE t.run_id=r.run_id AND t.run_id=%s AND t.status='running'""", (context['new_run'],))
            conn.commit()
            print(json.dumps(dict(schema=schema, stage='finalized_real_copied_run', public_measurements_written=0)))
        else:
            conn.execute(f'DROP SCHEMA {schema} CASCADE')
            conn.commit()
            args.context.unlink()
            print(json.dumps(dict(schema=schema, stage='removed_test_schema', public_measurements_written=0)))


if __name__ == '__main__':
    main()
