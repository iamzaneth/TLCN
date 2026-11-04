"""Read-only deployment audit. Prints counts/configuration only; never credentials/raw data.

PYTHONPATH=backend backend/.venv/bin/python scripts/audit_live_supabase.py --env-file .env
"""
import argparse
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file', type=Path)
    args = parser.parse_args()
    if args.env_file:
        for line in args.env_file.read_text().splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                name, value = line.split('=', 1)
                os.environ.setdefault(name.strip(), value.strip().strip('\"\''))
    from app.core.config import Settings
    from app.repositories.live import LiveRepository, LiveUnavailable
    from app.services.live.service import LiveService
    settings = Settings.from_env()
    repo = LiveRepository(settings)
    try:
        with repo.connect() as conn:
            tables = conn.execute("""SELECT c.relname,c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname='public' AND c.relname IN ('collection_runs','waqi_stations','waqi_snapshots','api_ninjas_locations','api_ninjas_snapshots','latest_waqi_by_station','latest_api_ninjas_by_province','live_location_events')""").fetchall()
            publication = conn.execute("SELECT pubname,schemaname,tablename FROM pg_publication_tables WHERE pubname='supabase_realtime'").fetchall()
            pg_net = conn.execute("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname='pg_net') AS installed").fetchone()['installed']
            triggers = conn.execute("SELECT event_object_table,trigger_name FROM information_schema.triggers WHERE trigger_schema='public' AND trigger_name LIKE 'live_%'").fetchall()
        live = LiveService(repo, settings)
        locations = live.locations()
        summary = live.summary()
        print(json.dumps(dict(checked_at_utc=datetime.now(timezone.utc).isoformat(), tables=tables,
                              realtime_publication=publication, triggers=triggers, pg_net_installed=pg_net, configured=len(locations),
                              spatial_status=dict(Counter(r.spatial_validation_status for r in locations)),
                              freshness=dict(Counter(r.freshness.status for r in locations)),
                              providers=[r.model_dump(mode='json') for r in summary.providers],
                              limits='Read-only DB/Storage audit. Does not prove deployed Edge Function code or Realtime delivery.'), indent=2))
    except LiveUnavailable as exc:
        print(json.dumps({'available':False,'error_code':exc.code,'message':'Supabase Live audit unavailable; check server configuration and network access.'}))
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()
