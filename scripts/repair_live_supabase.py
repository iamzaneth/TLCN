"""Audit or apply additive TLCN Supabase serving/collector repairs.

Defaults to a read-only plan. --apply requires verified project identity and writes
an owner-only schema/grant/Cron backup before changes. Never invokes collectors.
"""
import argparse
import base64
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
import psycopg
from psycopg.rows import dict_row
from app.core.config import Settings
from app.repositories.live import connection_options

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--restore-cron-credential', action='store_true', help='Restore missing collector_secret_key using the existing verified server API credential; never overwrite it')
    args = parser.parse_args()
    settings = Settings.from_env()
    uri = os.environ.get('SUPABASE_MIGRATION_DATABASE_URL') or settings.live_database_url
    options = connection_options(uri, 10)
    options['options'] = '-c statement_timeout=15000 -c lock_timeout=3000'
    user = options['user']
    if not user.startswith('postgres.'):
        raise SystemExit('Expected an explicitly identified Supabase pooler migration connection (postgres.<project-ref>)')
    ref = user.removeprefix('postgres.')
    endpoint = settings.live_supabase_url or 'https://' + ref + '.supabase.co'
    if urlsplit(endpoint).hostname != ref + '.supabase.co':
        raise SystemExit('Backend URL and migration connection identify different projects')
    key = settings.live_service_key
    if args.restore_cron_credential:
        if not key.startswith('eyJ'):
            raise SystemExit('Restore this Cron credential separately after verifying a new-format secret key against this project')
        claims = json.loads(base64.urlsafe_b64decode(key.split('.')[1] + '=='))
        if claims.get('role') != 'service_role' or claims.get('ref') != ref:
            raise SystemExit('Server credential is not a service-role key for the verified project')
    with psycopg.connect(**options, row_factory=dict_row) as conn:
        conn.execute("SET LOCAL lock_timeout='3s'; SET LOCAL statement_timeout='15s'")
        if not args.apply:
            conn.execute('SET TRANSACTION READ ONLY')
        identity = conn.execute('SELECT current_database() db,current_user AS role').fetchone()
        if identity['db'] != 'postgres':
            raise SystemExit('Unexpected target database')
        jobs = conn.execute('SELECT jobid,jobname,schedule,active,command FROM cron.job ORDER BY jobid').fetchall()
        plans = []
        for job in jobs:
            if job['jobname'] not in {'collect-waqi-hourly','collect-api-ninjas-hourly'}:
                continue
            function = 'collect-waqi' if 'waqi' in job['jobname'] else 'collect-api-ninjas'
            urls = re.findall(r"https://[^'\"\s]+", job['command'])
            if len(urls) != 1 or '/functions/v1/' + function not in urls[0]:
                raise SystemExit('Unexpected collector command; inspect privately before changing it')
            plans.append(dict(jobname=job['jobname'], schedule=job['schedule'], active=job['active'],
                              target_matches=urlsplit(urls[0]).hostname == ref+'.supabase.co'))
        pg_net = conn.execute("SELECT installed_version FROM pg_available_extensions WHERE name='pg_net'").fetchone()
        secret = conn.execute("SELECT id FROM vault.secrets WHERE name='collector_secret_key'").fetchone()
        print(json.dumps(dict(mode='apply' if args.apply else 'read_only', database=identity['db'],
                              pg_net_installed=bool(pg_net and pg_net['installed_version']), cron_key_present=bool(secret), jobs=plans)))
        if not args.apply:
            return
        backup = dict(created_at_utc=datetime.now(timezone.utc).isoformat(), jobs=jobs,
            objects=conn.execute("SELECT c.relname,c.relkind,c.relacl::text,c.relrowsecurity FROM pg_class c WHERE c.relnamespace='public'::regnamespace").fetchall(),
            grants=conn.execute("SELECT * FROM information_schema.role_table_grants WHERE table_schema='public'").fetchall(),
            views=conn.execute("SELECT viewname,definition FROM pg_views WHERE schemaname='public'").fetchall(),
            functions=conn.execute("SELECT pg_get_functiondef(p.oid) definition FROM pg_proc p WHERE p.pronamespace='public'::regnamespace AND p.prokind='f'").fetchall(),
            triggers=conn.execute("SELECT pg_get_triggerdef(t.oid) definition FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid WHERE c.relnamespace='public'::regnamespace AND NOT t.tgisinternal").fetchall(),
            policies=conn.execute("SELECT * FROM pg_policies WHERE schemaname='public'").fetchall(),
            publication=conn.execute("SELECT * FROM pg_publication_tables WHERE pubname='supabase_realtime'").fetchall())
        directory = ROOT/'.local/supabase-backups'
        directory.mkdir(parents=True, exist_ok=True); directory.chmod(0o700)
        path = directory/('live-repair-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
        with os.fdopen(os.open(path, os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as file:
            json.dump(backup,file,default=str,indent=2)
        conn.execute((ROOT/'supabase/operations/restore_collector_http.sql').read_text())
        conn.commit()
        if not secret and args.restore_cron_credential:
            conn.execute('SELECT vault.create_secret(%s,%s,%s)',(key,'collector_secret_key','Existing TLCN server API credential for existing collector Cron jobs'))
        for job in jobs:
            if job['jobname'] not in {'collect-waqi-hourly','collect-api-ninjas-hourly'}:
                continue
            function = 'collect-waqi' if 'waqi' in job['jobname'] else 'collect-api-ninjas'
            urls = re.findall(r"https://[^'\"\s]+",job['command'])
            corrected = job['command'].replace(urls[0],f'https://{ref}.supabase.co/functions/v1/{function}')
            if corrected != job['command']:
                conn.execute('SELECT cron.alter_job(%s,command:=%s)',(job['jobid'],corrected))
        conn.commit()
        conn.execute((ROOT/'supabase/migrations/202611040001_live_notifications.sql').read_text())
        conn.commit()
        print(json.dumps(dict(applied=True,backup=str(path.relative_to(ROOT)),existing_grants_preserved=True,collector_requests_issued=0)))


if __name__ == '__main__':
    try:
        main()
    except psycopg.Error as exc:
        print(json.dumps(dict(applied=False,code=exc.sqlstate or 'database_connection_failed',message='Repair failed; inspect server permissions privately. No credentials were logged.')))
        raise SystemExit(1) from None
