"""Airflow-specific operators and runtime checks for the Lakehouse DAGs."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta
from urllib.request import urlopen

from airflow.exceptions import AirflowException
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.utils.template import literal
from docker.types import Mount

from lakehouse_config import (
    SHA256,
    expected_utc_hours,
    parse_supabase_jdbc,
    validate_missing_hour_limit,
)


LOG = logging.getLogger(__name__)
SPARK_IMAGE = os.getenv(
    "LAKEHOUSE_SPARK_IMAGE", "air-quality-spark:3.5.4-iceberg-1.7.1"
)
RCLONE_IMAGE = os.getenv("LAKEHOUSE_RCLONE_IMAGE", "rclone/rclone:1.75.2")
DOCKER_URL = os.getenv("DOCKER_HOST", "tcp://docker-proxy:2375")
NETWORK = os.getenv("LAKEHOUSE_DOCKER_NETWORK", "lakehouse-net")

SPARK_MOUNTS = [
    Mount("/opt/spark/work-dir/jobs", "air-quality-airflow-spark-jobs", type="volume", read_only=True),
    Mount("/opt/spark/conf", "air-quality-airflow-spark-config", type="volume", read_only=True),
    Mount("/opt/spark/work-dir/lakehouse/silver", "air-quality-airflow-silver-definition", type="volume", read_only=True),
    Mount("/opt/spark/work-dir/lakehouse/gold", "air-quality-airflow-gold-definition", type="volume", read_only=True),
    Mount("/opt/spark/work-dir/landing", "air-quality-airflow-landing-data", type="volume", read_only=True),
    Mount("/opt/spark/work-dir/supabase-sync", "air-quality-airflow-supabase-sync", type="volume", read_only=True),
]

RCLONE_MOUNTS = [
    Mount("/opt/spark/work-dir/jobs", "air-quality-airflow-spark-jobs", type="volume", read_only=True),
    Mount("/data", "air-quality-airflow-supabase-sync", type="volume", read_only=False),
]


def _private_environment() -> dict[str, str]:
    names = (
        "MINIO_ROOT_USER",
        "MINIO_ROOT_PASSWORD",
        "AWS_CONNECTION_STRING",
        "AWS_SECRET_KEY",
    )
    environment = {
        name: os.environ[name] for name in names if os.environ.get(name)
    }
    # Iceberg S3FileIO uses AWS SDK v2, which requires an explicit region even
    # for the local MinIO endpoint. DockerOperator tasks do not inherit the
    # spark-master service environment.
    region = os.getenv("AWS_REGION", "us-east-1")
    environment["AWS_REGION"] = region
    environment["AWS_DEFAULT_REGION"] = os.getenv("AWS_DEFAULT_REGION", region)
    return environment


def spark_task(
    *,
    task_id: str,
    application: str,
    application_args: list[str],
    driver_memory: str,
    pool: str,
    py_files: str | None = None,
    retries: int = 1,
) -> DockerOperator:
    command = spark_command(
        application=application,
        application_args=application_args,
        driver_memory=driver_memory,
        py_files=py_files,
    )
    return DockerOperator(
        task_id=task_id,
        command=command,
        **_spark_operator_kwargs(pool=pool, retries=retries),
    )


def spark_command(
    *,
    application: str,
    application_args: list[str],
    driver_memory: str,
    py_files: str | None = None,
) -> list[str]:
    command = [
        "/opt/spark/bin/spark-submit",
        "--master",
        "local[1]",
        "--driver-memory",
        driver_memory,
        "--conf",
        "spark.sql.shuffle.partitions=4",
    ]
    if py_files:
        command.extend(["--py-files", py_files])
    command.extend([application, *application_args])
    return command


def _spark_operator_kwargs(*, pool: str, retries: int) -> dict:
    return {
        "image": SPARK_IMAGE,
        "docker_url": DOCKER_URL,
        # Pin the API so Docker SDK does not depend on proxy /version
        # negotiation. v1.45 is sufficient for these container operations and
        # is accepted by current Docker daemons and proxy v0.5.0.
        "api_version": os.getenv("LAKEHOUSE_DOCKER_API_VERSION", "1.45"),
        "network_mode": NETWORK,
        "mounts": SPARK_MOUNTS,
        "mount_tmp_dir": False,
        "auto_remove": "success",
        "force_pull": False,
        "private_environment": _private_environment(),
        "pool": pool,
        "retries": retries,
        "retry_delay": timedelta(minutes=10),
        "execution_timeout": timedelta(hours=8),
        "do_xcom_push": False,
    }


def mapped_spark_task(*, task_id: str, commands, pool: str, retries: int = 1):
    """Map one DockerOperator per complete spark-submit command."""
    return DockerOperator.partial(
        task_id=task_id,
        **_spark_operator_kwargs(pool=pool, retries=retries),
    ).expand(command=commands)


def check_supabase_s3_config() -> None:
    required = (
        "SUPABASE_S3_ENDPOINT",
        "SUPABASE_S3_REGION",
        "SUPABASE_S3_ACCESS_KEY_ID",
        "SUPABASE_S3_SECRET_ACCESS_KEY",
    )
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise AirflowException(
            "Missing Supabase S3 settings for rclone: " + ", ".join(missing)
        )
    endpoint = os.environ["SUPABASE_S3_ENDPOINT"]
    if not endpoint.startswith("https://") or not endpoint.endswith("/storage/v1/s3"):
        raise AirflowException(
            "SUPABASE_S3_ENDPOINT must be the HTTPS endpoint ending in /storage/v1/s3"
        )


def _rclone_private_environment() -> dict[str, str]:
    return {
        "RCLONE_CONFIG_SUPABASE_TYPE": "s3",
        "RCLONE_CONFIG_SUPABASE_PROVIDER": "Other",
        "RCLONE_CONFIG_SUPABASE_ACCESS_KEY_ID": os.environ.get(
            "SUPABASE_S3_ACCESS_KEY_ID", ""
        ),
        "RCLONE_CONFIG_SUPABASE_SECRET_ACCESS_KEY": os.environ.get(
            "SUPABASE_S3_SECRET_ACCESS_KEY", ""
        ),
        "RCLONE_CONFIG_SUPABASE_ENDPOINT": os.environ.get(
            "SUPABASE_S3_ENDPOINT", ""
        ),
        "RCLONE_CONFIG_SUPABASE_REGION": os.environ.get("SUPABASE_S3_REGION", ""),
        "RCLONE_CONFIG_SUPABASE_FORCE_PATH_STYLE": "true",
        "RCLONE_CONFIG_SUPABASE_NO_CHECK_BUCKET": "true",
        "SUPABASE_S3_BUCKET": os.getenv("SUPABASE_S3_BUCKET", "raw-api"),
        "RCLONE_TRANSFERS": os.getenv("RCLONE_TRANSFERS", "8"),
        "RCLONE_CHECKERS": os.getenv("RCLONE_CHECKERS", "16"),
        "RCLONE_RETRIES": os.getenv("RCLONE_RETRIES", "5"),
        "RCLONE_LOW_LEVEL_RETRIES": os.getenv("RCLONE_LOW_LEVEL_RETRIES", "10"),
        "RCLONE_CONNECT_TIMEOUT": os.getenv("RCLONE_CONNECT_TIMEOUT", "15s"),
        "RCLONE_IO_TIMEOUT": os.getenv("RCLONE_IO_TIMEOUT", "5m"),
    }


def rclone_supabase_task(
    *, task_id: str, source: str, hour_prefixes: str, batch_id: str
) -> DockerOperator:
    if source not in {"waqi", "api_ninjas"}:
        raise ValueError(f"Unsupported Supabase source: {source}")
    destination = f"/data/{source}/{batch_id}"
    return DockerOperator(
        task_id=task_id,
        image=RCLONE_IMAGE,
        entrypoint=["/bin/sh"],
        command=[
            literal("/opt/spark/work-dir/jobs/bronze/rclone_supabase_day.sh"),
            source,
            hour_prefixes,
            destination,
        ],
        docker_url=DOCKER_URL,
        api_version=os.getenv("LAKEHOUSE_DOCKER_API_VERSION", "1.45"),
        network_mode=NETWORK,
        mounts=RCLONE_MOUNTS,
        user=os.getenv("LAKEHOUSE_DATA_USER", "1000:1000"),
        mount_tmp_dir=False,
        auto_remove="success",
        force_pull=False,
        private_environment=_rclone_private_environment(),
        pool="bronze_sync",
        retries=2,
        retry_delay=timedelta(minutes=5),
        execution_timeout=timedelta(hours=2),
        do_xcom_push=False,
    )


def check_services() -> None:
    endpoints = {
        "Docker API proxy": "http://docker-proxy:2375/_ping",
        "MinIO": "http://minio:9000/minio/health/live",
        "Nessie": "http://nessie:19120/api/v2/config",
        "Trino": "http://trino:8080/v1/info",
    }
    failures = []
    for name, endpoint in endpoints.items():
        try:
            with urlopen(endpoint, timeout=10) as response:
                if response.status >= 300:
                    failures.append(f"{name}: HTTP {response.status}")
        except Exception as exc:  # network errors need the endpoint in task log
            failures.append(f"{name}: {type(exc).__name__}: {exc}")
    if failures:
        raise AirflowException("Service checks failed: " + "; ".join(failures))


def audit_supabase_collection_runs(window: dict) -> dict:
    """Check daily collection coverage without fabricating missing hours."""
    import psycopg2

    jdbc = os.environ.get("AWS_CONNECTION_STRING", "")
    settings = parse_supabase_jdbc(jdbc)
    start = datetime.fromisoformat(window["window_start_utc"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(window["window_end_utc"].replace("Z", "+00:00"))
    expected = expected_utc_hours(start, end)
    if len(expected) != 24:
        raise AirflowException(f"Expected a 24-hour Vietnam daily window, got {len(expected)}")
    max_missing = validate_missing_hour_limit(
        os.getenv("AIRFLOW_SUPABASE_MAX_MISSING_HOURS", "23")
    )

    query = """
        SELECT source, scheduled_hour_utc, status, attempt_number,
               manifest_object_path, manifest_sha256
        FROM public.collection_runs
        WHERE source IN ('waqi', 'api_ninjas')
          AND scheduled_hour_utc >= %s
          AND scheduled_hour_utc < %s
          AND status IN ('succeeded', 'partial')
        ORDER BY source, scheduled_hour_utc, attempt_number DESC
    """
    with psycopg2.connect(
        **settings,
        sslmode="require",
        connect_timeout=15,
        options="-c default_transaction_read_only=on",
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, (start, end))
            rows = cursor.fetchall()

    summary = {}
    for source in ("waqi", "api_ninjas"):
        by_hour = {}
        for row_source, hour, status, attempt, manifest_path, manifest_sha in rows:
            if row_source != source:
                continue
            normalized = hour.astimezone(start.tzinfo)
            # Query ordering makes the highest eligible attempt win.
            by_hour.setdefault(
                normalized,
                (status, attempt, manifest_path, manifest_sha),
            )
        missing = sorted(expected - set(by_hour))
        invalid = [
            hour
            for hour, (_, _, path, digest) in by_hour.items()
            if not path or not SHA256.fullmatch(str(digest))
        ]
        if invalid:
            raise AirflowException(
                f"Supabase audit failed for {source}: "
                f"invalid_manifests={[value.isoformat() for value in sorted(invalid)]}"
            )
        if len(missing) > max_missing:
            raise AirflowException(
                f"Supabase audit failed for {source}: eligible_hours={len(by_hour)}/24, "
                f"missing_hours={[value.isoformat() for value in missing]}, "
                f"allowed_missing_hours={max_missing}"
            )
        if missing:
            LOG.warning(
                "Supabase coverage warning source=%s eligible_hours=%d/24 "
                "missing_hours=%s allowed_missing_hours=%d; pipeline continues without fabricated rows",
                source,
                len(by_hour),
                [value.isoformat() for value in missing],
                max_missing,
            )
        partial = sum(value[0] == "partial" for value in by_hour.values())
        summary[source] = {
            "eligible_hours": len(by_hour),
            "partial_hours": partial,
            "missing_hours": [value.isoformat() for value in missing],
            "coverage_ratio": len(by_hour) / 24,
        }
        LOG.info(
            "Supabase audit source=%s eligible_hours=%d/24 partial=%d missing=%d",
            source,
            len(by_hour),
            partial,
            len(missing),
        )
    return summary


def _gold_trino_rows(sql: str) -> list[dict]:
    """Bounded local Trino reads for destructive-operation preflight only."""
    import json
    import time
    from urllib.parse import urlsplit
    from urllib.request import Request
    uri = os.getenv('LAKEHOUSE_TRINO_URI', 'http://trino:8080').rstrip('/')
    url, payload = uri + '/v1/statement', sql.encode()
    deadline = time.monotonic() + 90
    columns, rows = [], []
    while url:
        if time.monotonic() >= deadline or urlsplit(url).netloc != urlsplit(uri).netloc:
            raise AirflowException('Trino preflight deadline or nextUri host mismatch')
        req = Request(url, data=payload, headers={'X-Trino-User':'airflow_gold_preflight','X-Trino-Time-Zone':'UTC'})
        with urlopen(req, timeout=max(.1,min(10,deadline-time.monotonic()))) as response:
            page = json.load(response)
        if page.get('error'):
            raise AirflowException('Gold preflight query failed: ' + page['error'].get('errorName','unknown'))
        if page.get('columns'):
            columns = [c['name'] for c in page['columns']]
        rows.extend(dict(zip(columns,row)) for row in page.get('data',[]))
        if len(rows) > 2048:
            raise AirflowException('Gold preflight metadata result budget exceeded')
        url, payload = page.get('nextUri'), None
    return rows


def inspect_cams_silver(dataset_id: str) -> dict:
    """Find real source scope before any Gold reset; no upstream writes."""
    import json
    from lakehouse_config import DATASET_ID
    if not isinstance(dataset_id,str) or not DATASET_ID.fullmatch(dataset_id):
        raise ValueError('Invalid CAMS dataset ID')
    quoted = "'" + dataset_id.replace("'","''") + "'"
    dataset = _gold_trino_rows('SELECT source_system,source_version FROM iceberg.silver.dataset WHERE dataset_id='+quoted)
    if dataset != [dict(source_system='cams',source_version='EAC4-hourly-v1')]:
        raise AirflowException('Expected the real EAC4-hourly-v1 CAMS dataset; validation/fallback sources are not accepted')
    refs = _gold_trino_rows('SELECT snapshot_id FROM iceberg.silver."cams_cube_standard$refs" WHERE name=\'main\'')
    if len(refs)!=1 or type(refs[0]['snapshot_id']) is not int:
        raise AirflowException('No unique current Silver CAMS snapshot')
    snap = refs[0]['snapshot_id']
    scope = _gold_trino_rows('SELECT min(c.valid_time) first_utc,max(c.valid_time) last_utc,count(*) source_rows,'
        "count(DISTINCT c.valid_time) observed_hours,count(DISTINCT c.grid_id) grids,count_if(c.valid_time<>date_trunc('hour',c.valid_time)) misaligned_hours "
        'FROM iceberg.silver.cams_cube_standard FOR VERSION AS OF '+str(snap)+' c '
        'JOIN iceberg.silver.ingestion_run r ON r.run_id=c.ingestion_run_id '
        "WHERE r.status='succeeded' AND c.dataset_id="+quoted)[0]
    if not scope['source_rows'] or scope['grids']!=1 or scope['source_rows']!=scope['observed_hours'] or scope['misaligned_hours']:
        raise AirflowException('Empty, conflicting or incompatible-grid Silver input; Gold reset blocked')
    expected = dict(pm2p5='ug/m3',pm10='ug/m3',co='ug/m3',no2='ug/m3',so2='ug/m3',o3='ug/m3',pm1='ug/m3',
        aod550='1',co_column='mg/m2',no2_column='mg/m2',so2_column='mg/m2',o3_column='mg/m2',
        t2m='degC',d2m='degC',t_model='degC',sp='hPa',mslp='hPa',u10='m/s',v10='m/s',q_model='kg/kg')
    registry = _gold_trino_rows('SELECT s.column_name,s.standard_unit,s.quality_status,s.conversion_metadata '
        'FROM iceberg.silver.cams_cube_standard_source s JOIN iceberg.silver.ingestion_run r '
        "ON s.ingestion_run_id=r.run_id WHERE r.status='succeeded' AND s.dataset_id="+quoted)
    found = set()
    for row in registry:
        name = row['column_name']
        if name not in expected:
            continue
        semantics = json.loads(row['conversion_metadata'])['source_time']
        if row['standard_unit']!=expected[name] or row['quality_status']!='validated' or semantics.get('stepType')!='instant' or semantics.get('dataType')!='an':
            raise AirflowException('Silver variable unit/QC/analysis contract failed: '+name)
        found.add(name)
    if found!=set(expected):
        raise AirflowException('Silver is missing required CAMS variable mappings')
    columns = _gold_trino_rows("SELECT column_name FROM iceberg.information_schema.columns WHERE table_schema='silver' AND table_name='cams_cube_standard'")
    if not found.issubset({r['column_name'] for r in columns}):
        raise AirflowException('Silver physical cube schema lacks required variables')
    return dict(scope,cube_snapshot_id=snap,metric_count=20,dataset_id=dataset_id)


def check_cams_chunk_coverage(config: dict) -> None:
    """Detect empty chunks before reset, while leaving individual missing hours explicit."""
    from datetime import date,time,timezone
    vn = timezone(timedelta(hours=7))
    lower = datetime.combine(date.fromisoformat(config['start_date']),time(),vn).astimezone(timezone.utc)
    upper = datetime.combine(date.fromisoformat(config['end_date']),time(),vn).astimezone(timezone.utc)
    sql = ("SELECT cast(floor(date_diff('day',DATE '"+config['start_date']+"',"
           "cast(c.valid_time AT TIME ZONE 'Asia/Ho_Chi_Minh' AS date))/"+str(config['chunk_days'])+".0) AS integer) chunk_index "
           'FROM iceberg.silver.cams_cube_standard FOR VERSION AS OF '+str(config['silver_scope']['cube_snapshot_id'])+' c '
           'JOIN iceberg.silver.ingestion_run r ON r.run_id=c.ingestion_run_id '
           "WHERE r.status='succeeded' AND c.dataset_id='"+config['dataset_id']+"' "
           "AND c.valid_time>=TIMESTAMP '"+lower.strftime('%Y-%m-%d %H:%M:%S')+" UTC' "
           "AND c.valid_time<TIMESTAMP '"+upper.strftime('%Y-%m-%d %H:%M:%S')+" UTC' GROUP BY 1")
    present = {r['chunk_index'] for r in _gold_trino_rows(sql)}
    missing = sorted(set(range(len(config['chunks'])))-present)
    if missing:
        raise AirflowException('No successful Silver observations in requested chunks '+str(missing[:20])+'; reset is blocked')
