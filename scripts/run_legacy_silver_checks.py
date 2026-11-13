"""Run one short Spark check with no production mounts, network or credentials.

Each invocation retains a Markdown report and the complete Docker log. These
checks exercise local Iceberg; they do not certify a complete Airflow DagRun.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    'waqi': 'legacy_waqi_end_to_end',
    'emissions': 'legacy_emissions_end_to_end',
    'geography': 'legacy_geography_end_to_end',
    'cams': 'legacy_cams_end_to_end',
    'snapshot': 'legacy_snapshot_spark_integration',
    'publication': 'legacy_publication_end_to_end',
    'provider': 'legacy_provider_end_to_end',
}


def source_hashes():
    paths = list((ROOT / 'spark/jobs').rglob('*.py'))
    paths += list((ROOT / 'spark/jobs').rglob('*.sql'))
    paths += list((ROOT / 'spark/jobs').rglob('*.json'))
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(paths) if '__pycache__' not in p.parts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=CASES, required=True)
    parser.add_argument('--image', default='air-quality-spark:3.5.4-iceberg-1.7.1')
    parser.add_argument('--timeout', type=int, default=180)
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error('--timeout must be positive')
    image = subprocess.run(['docker', 'image', 'inspect', '--format', '{{.Id}}', args.image],
                           check=True, capture_output=True, text=True).stdout.strip()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid4().hex[:8]
    output = ROOT / 'reports/legacy-silver-checks' / (stamp + '-' + args.case)
    output.mkdir(parents=True, exist_ok=False)
    name = 'tlcn-legacy-check-' + uuid4().hex
    command = ['docker', 'run', '--rm', '--pull', 'never', '--name', name,
               '--network', 'none', '--label', 'aq.acceptance=legacy-silver',
               '--mount', 'type=bind,src=' + str(ROOT / 'spark/jobs') + ',dst=/opt/spark/work-dir/jobs,readonly',
               '-e', 'SPARK_LOCAL_IP=127.0.0.1',
               '-e', 'PYTHONPATH=/opt/spark/work-dir/jobs/lakehouse']
    if args.case == 'cams':
        landing = ROOT / 'data/landing/CAMS/EAC4'
        if len(list(landing.glob('*/2003.grib'))) != 20:
            parser.error('CAMS check requires 20 annual 2003 GRIB files; only their first two messages are read')
        command += ['--mount', 'type=bind,src=' + str(landing) + ',dst=/opt/spark/work-dir/landing/CAMS/EAC4,readonly']
    # Resolve the tag before execution so concurrent retagging cannot change
    # the image recorded in the report. No Compose env/config/volume is used.
    command += ['--entrypoint', '/opt/spark/bin/spark-submit', image,
                '--master', 'local[1]',
                '--jars', '/opt/spark/custom-jars/iceberg-spark-runtime-3.5_2.12-1.7.1.jar',
                '--conf', 'spark.sql.extensions=org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions',
                '/opt/spark/work-dir/jobs/lakehouse/tests/' + CASES[args.case] + '.py']
    before = source_hashes()
    (output / 'source-hashes.json').write_text(json.dumps(before, sort_keys=True, indent=2) + '\n')
    started = time.monotonic()
    exit_code = None
    timed_out = False
    error = None
    print('Running ' + args.case + '; report: ' + str(output / 'report.md'), flush=True)
    try:
        with (output / 'spark.log').open('w') as log:
            exit_code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT,
                                       timeout=args.timeout).returncode
    except subprocess.TimeoutExpired:
        timed_out = True
        # Stop only this invocation's disposable local container. Production
        # containers and retained acceptance objects are never cleanup targets.
        subprocess.run(['docker', 'stop', '--time', '5', name], capture_output=True, timeout=15)
    except OSError as exc:
        error = str(exc)
    finally:
        unchanged = before == source_hashes()
        marker = CASES[args.case].upper() + '_PASSED'
        # The snapshot script predates the shared naming convention.
        if args.case == 'snapshot':
            marker = 'LEGACY_SNAPSHOT_SPARK_INTEGRATION_PASSED'
        log_path = output / 'spark.log'
        completed = log_path.exists() and marker in log_path.read_text(errors='replace')
        passed = exit_code == 0 and completed and unchanged and not timed_out
        report = (
            '# Legacy Silver isolated check\n\n'
            f'- Case: `{args.case}`\n- Result: **{"PASS" if passed else "FAIL"}**\n'
            f'- Image: `{image}`\n- Exit code: `{exit_code}`\n'
            f'- Timed out: `{timed_out}`\n- Completion marker: `{completed}`\n'
            f'- Source unchanged: `{unchanged}`\n- Elapsed: {time.monotonic() - started:.1f} seconds\n'
            f'- Error: `{error}`\n\n'
            'Network disabled; only jobs and optional CAMS inputs mounted read-only. '
            'Iceberg warehouse is temporary inside the disposable container. '
            'No production catalog, credentials, publication pointer or persistent volume is mounted.\n\n'
            'These scripts mock the Bronze mirror/sidecars for transform tests; '
            'they do not test complete S3 ingestion or Airflow orchestration.\n\n'
            'Evidence: [Spark log](spark.log), [source hashes](source-hashes.json).\n\n'
            '```bash\n' + shlex.join(command) + '\n```\n'
        )
        (output / 'report.md').write_text(report)
        print('PASS' if passed else 'FAIL', flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
