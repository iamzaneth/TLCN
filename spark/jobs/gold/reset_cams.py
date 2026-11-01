"""Explicit CAMS current-view reset. No source writes, file deletion or snapshot expiry.

Dry-run by default. --apply removes CAMS rows and their publication declarations,
so old CAMS releases cease to be supported rollback targets. Other source releases
and native tables are retained. Historical Iceberg files remain until a separately
reviewed retention operation. Run exclusively under the shared writer pool.
"""
import argparse
import fcntl
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

NATIVE = {'fact_waqi_station_daily_native', 'fact_emission_aggregate_native',
          'fact_emission_source_native', 'mart_emission_country_period_native'}


def plan_reset(releases, series, timelines):
    targets = {r['release_id'] for r in releases
               if any(k.endswith('.cams_cube_standard') for k in json.loads(r['input_snapshots_json']))}
    targets.update(r['release_id'] for r in series if r['source_system'] == 'cams')
    other = {r['release_id'] for r in series if r['source_system'] != 'cams'}
    if targets & other:
        raise ValueError('Refuse reset: a release mixes CAMS with another source')
    timeline_ids = set()
    from timeline import unpack_manifest
    for record in timelines:
        manifest = unpack_manifest(json.loads(record['manifest_json']))
        segments = manifest['segments']
        touches = any(s.get('release_id') in targets or any(v.get('source_system') == 'cams' for v in s.get('series', [])) for s in segments)
        if not touches:
            continue
        if any((s.get('release_id') and s['release_id'] not in targets)
               or any(v.get('source_system') != 'cams' for v in s.get('series', [])) for s in segments):
            raise ValueError('Refuse reset: historical timeline mixes CAMS with another source')
        timeline_ids.add(record['timeline_id'])
    for release in releases:
        if release['release_id'] in targets and set(json.loads(release['output_snapshots_json'])) & NATIVE:
            raise ValueError('Refuse reset: CAMS release owns native output tables')
    return dict(release_ids=sorted(targets), timeline_ids=sorted(timeline_ids))


def main():
    from runtime import spark_session, identifier
    from validation import KEYS
    from pyspark.sql import functions as F
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--schema', required=True, type=identifier)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if args.schema != 'gold' and not args.schema.startswith(('gold_rebuild_', 'gold_test_')):
        raise ValueError('Reset is restricted to a Gold namespace')
    with open('/tmp/tlcn-gold-writer.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        spark = spark_session()
        try:
            prefix = 'nessie.' + args.schema + '.'
            def records(name):
                return [r.asDict(recursive=True) for r in spark.table(prefix + name).collect()] if spark.catalog.tableExists(prefix + name) else []
            releases = records('gold_release')
            series = records('dim_air_quality_series')
            timelines = records('gold_timeline') + records('gold_timeline_current')
            plan = plan_reset(releases, series, timelines)
            ids, tids = plan['release_ids'], plan['timeline_ids']
            names = set(KEYS) | {'fact_environmental_hourly', 'mart_environmental_daily',
                'mart_environmental_monthly', 'fact_air_quality_hourly_estimated',
                'fact_model_aqi_hourly', 'fact_model_aqi_daily', 'serve_air_quality_daily'}
            counts = {name: spark.table(prefix + name).filter(F.col('release_id').isin(ids)).count()
                      for name in sorted(names) if spark.catalog.tableExists(prefix + name)} if ids else {}
            plan.update(schema=args.schema, dry_run=not args.apply, rows=counts,
                        snapshot_expiration=False, object_deletion=False)
            print('CAMS_RESET_PLAN ' + json.dumps(plan, sort_keys=True), flush=True)
            if not args.apply or not ids:
                return
            # Remove serving declarations first. Facts stay readable through already
            # pinned snapshots for in-flight requests, until readers finish.
            def delete(name, key, values):
                if values and spark.catalog.tableExists(prefix + name):
                    clause = ','.join("'" + str(v).replace("'", "''") + "'" for v in values)
                    spark.sql('DELETE FROM ' + prefix + name + ' WHERE ' + key + ' IN (' + clause + ')')
            delete('gold_current_release', 'release_id', ids)
            delete('gold_timeline_current', 'timeline_id', tids)
            delete('gold_serving_manifest', 'timeline_id', tids)
            for name in sorted(counts):
                delete(name, 'release_id', ids)
            delete('gold_timeline', 'timeline_id', tids)
            # Registry last makes retry discoverable after a partial cleanup.
            delete('gold_release', 'release_id', ids)
            print('CAMS_RESET_APPLIED ' + json.dumps(dict(release_ids=ids,
                native_tables_untouched=sorted(NATIVE), physical_snapshot_files_retained=True)), flush=True)
        finally:
            spark.stop()

if __name__ == '__main__':
    main()
