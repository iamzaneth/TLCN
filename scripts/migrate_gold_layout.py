#!/usr/bin/env python3
"""Check or apply the fenced Gold month-and-granularity migration."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from lakehouse_ops import ROOT, call, compose, metadata_sql


FACTS = ('fact_pollutant_measurement', 'fact_environmental_measurement', 'fact_pollutant_iaqi')
SCHEMA = 'iceberg.aq_gold'


def query(cmd, sql):
    output = call(cmd + ['exec', '-T', 'trino', 'trino', '--output-format', 'JSON', '--execute', sql], True)
    return [json.loads(line) for line in output.splitlines() if line.strip()]


def inspect_layout(cmd):
    publications = query(cmd, f"""
        SELECT p.publication_id, p.snapshots_json, p.validation_json
        FROM {SCHEMA}.current c JOIN {SCHEMA}.publication p
          ON c.publication_id=p.publication_id AND c.snapshots_json=p.snapshots_json
        WHERE c.channel='history'
    """)
    if len(publications) != 1:
        raise ValueError('Expected one active Gold publication')
    publication = publications[0]
    pins = json.loads(publication['snapshots_json'])
    metadata = json.loads(publication['validation_json'])
    if not metadata.get('_activation_eligible', True) or metadata.get('failure_probe_only'):
        raise ValueError('The active Gold publication is not eligible for migration')
    plans = {}
    for table in FACTS:
        pin = pins[f'nessie.aq_gold.{table}']
        if type(pin) is not int or pin <= 0:
            raise ValueError(f'Invalid publication snapshot for {table}')
        snapshots = query(cmd, f"""SELECT summary['total-records'] AS rows,
                   summary['total-files-size'] AS bytes
            FROM {SCHEMA}."{table}$snapshots" WHERE snapshot_id={pin}""")
        if len(snapshots) != 1:
            raise ValueError(f'Published snapshot {pin} is unavailable for {table}')
        heads = query(cmd, f'SELECT snapshot_id FROM {SCHEMA}."{table}$refs" WHERE name=\'main\'')
        ddl = query(cmd, f'SHOW CREATE TABLE {SCHEMA}.{table}')[0]['Create Table']
        spec = re.search(r'partitioning\s*=\s*ARRAY\[([^\]]*)\]', ddl)
        fields = re.findall(r"'([^']+)'", spec.group(1)) if spec else []
        new_spec = ['month(period_start_utc)', 'granularity']
        if fields not in (new_spec[:1], new_spec):
            raise ValueError(f'Unexpected partition specification for {table}: {fields}')
        ready = heads == [{'snapshot_id': pin}] and fields == new_spec
        if ready:
            # Grain is required in these facts. A null partition value means
            # a live file still belongs to the old month-only layout.
            old_files = query(cmd, f'SELECT count_if(partition.granularity IS NULL) AS old_files '
                                   f'FROM {SCHEMA}."{table}$files" WHERE content=0')
            ready = old_files[0]['old_files'] == 0
        snapshot = snapshots[0]
        plans[table] = dict(snapshot=pin, rows=int(snapshot['rows']), bytes=int(snapshot['bytes']), ready=ready)
    metadata_ready = all(key in metadata for key in ('dashboard_bounds_v1', 'source_availability_v1'))
    return publication['publication_id'], pins, plans, metadata_ready


def check_writer_environment(cmd, pending_bytes):
    source_dir = ROOT / 'spark/jobs/lakehouse'
    for file in ('core.py', 'run.py', 'schema.sql'):
        mounted = call(cmd + ['exec', '-T', 'spark-master', 'sha256sum',
                              '/opt/spark/work-dir/jobs/lakehouse/' + file], True).split()[0]
        if mounted != hashlib.sha256((source_dir / file).read_bytes()).hexdigest():
            raise ValueError(f'Spark is running with a different checkout of {file}')
    lease = metadata_sql(cmd, "SELECT count(*) FROM variable WHERE key='aq_active_build';")
    if lease.strip() != '0':
        raise ValueError('A Lakehouse build lease is active')
    check = ("import sys; sys.path.insert(0, '/opt/airflow/dags'); "
             "from lakehouse_workflows import running_spark_writers; print(running_spark_writers())")
    if call(cmd + ['exec', '-T', 'airflow-scheduler', 'python', '-c', check], True).strip() != 'False':
        raise ValueError('A Spark writer is running')
    if pending_bytes:
        disks = call(cmd + ['exec', '-T', 'minio', 'df', '-Pk', '/data'], True)
        available = int(disks.splitlines()[-1].split()[-3]) * 1024
        if available < 2 * pending_bytes:
            raise ValueError(f'MinIO has {available} bytes free; need {2 * pending_bytes} bytes for rewrite headroom')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='Report the current state without writing (default)')
    mode.add_argument('--apply', action='store_true', help='Apply the migration when needed')
    parser.add_argument('--compose', type=Path, default=ROOT / 'docker-compose.yml')
    parser.add_argument('--project', default='air-quality-lakehouse')
    args = parser.parse_args()
    config = args.compose.resolve()
    cmd = compose(config, args.project)
    prior, pins, facts, metadata_ready = inspect_layout(cmd)
    ready = metadata_ready and all(plan['ready'] for plan in facts.values())
    print(json.dumps(dict(publication=prior, status='ready' if ready else 'pending',
                          metadata_ready=metadata_ready, facts=facts), indent=2), flush=True)
    if ready or not args.apply:
        return
    check_writer_environment(cmd, sum(plan['bytes'] for plan in facts.values() if not plan['ready']))
    call([sys.executable, str(ROOT / 'scripts/lakehouse_ops.py'), 'process',
          '--compose', str(config), '--project', args.project, '--', '--optimize-metric-layout',
          '--expected-publication', prior])
    active, active_pins, updated, metadata_ready = inspect_layout(cmd)
    if not metadata_ready or any(not plan['ready'] or plan['rows'] != facts[name]['rows']
                                 for name, plan in updated.items()):
        raise ValueError('Post-migration layout or record-count verification failed')
    if active_pins.keys() != pins.keys() or any(
        active_pins[name] != pin for name, pin in pins.items()
        if name not in {f'nessie.aq_gold.{table}' for table in FACTS}
    ):
        raise ValueError('Post-migration verification found another change to the publication')
    print(f'Active publication: {active}\nPrevious publication: {prior}')


if __name__ == '__main__':
    try:
        main()
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f'Gold migration: {exc}')
