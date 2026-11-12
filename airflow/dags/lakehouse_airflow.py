"""Airflow operators and checks for canonical historical builds."""

from __future__ import annotations


import logging


import os


from datetime import datetime, timedelta


from urllib.request import urlopen


from airflow.exceptions import AirflowException


from airflow.providers.docker.operators.docker import DockerOperator as BaseDockerOperator


from airflow.utils.template import literal


from docker.types import Mount


LOG = logging.getLogger(__name__)


class DockerOperator(BaseDockerOperator):
    """Fence every Spark launch, including retries after an orphaned worker."""

    def pre_execute(self, context):
        super().pre_execute(context)
        from airflow.models import Variable
        from lakehouse_workflows import running_spark_writers
        run=context.get('dag_run')
        if run is None:raise AirflowException('Spark writer requires an owning DagRun')
        owner={'dag_id':run.dag_id,'run_id':run.run_id}
        lease=Variable.get('aq_active_build',default_var=None,deserialize_json=True)
        if lease!=owner:raise AirflowException('Spark writer does not own the active build lease')
        try:
            active=running_spark_writers()
        except Exception as exc:
            raise AirflowException('Cannot verify that previous Spark writers stopped; launch refused') from exc
        if active:
            raise AirflowException('Previous Spark writer is still running; launch refused before creating another container')


SPARK_IMAGE = os.getenv(
    "LAKEHOUSE_SPARK_IMAGE", "air-quality-spark:3.5.4-iceberg-1.7.1"
)


DOCKER_URL = os.getenv("DOCKER_HOST", "tcp://docker-proxy:2375")


NETWORK = os.getenv("LAKEHOUSE_DOCKER_NETWORK", "lakehouse-net")


VOLUME_PREFIX = os.getenv("LAKEHOUSE_VOLUME_PREFIX", "air-quality-airflow")


SPARK_MOUNTS = [
    Mount("/opt/spark/work-dir/jobs", VOLUME_PREFIX + "-spark-jobs", type="volume", read_only=True),
    Mount("/opt/spark/conf", VOLUME_PREFIX + "-spark-config", type="volume", read_only=True),
    Mount("/opt/spark/work-dir/landing", VOLUME_PREFIX + "-landing-data", type="volume", read_only=True),
    Mount("/opt/spark/work-dir/supabase-sync", VOLUME_PREFIX + "-supabase-sync", type="volume", read_only=True),
]
if os.getenv('LAKEHOUSE_WRITER_LOCK_VOLUME'):
    SPARK_MOUNTS.append(Mount('/opt/spark/work-dir/locks',os.environ['LAKEHOUSE_WRITER_LOCK_VOLUME'],type='volume'))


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
    if os.getenv('LAKEHOUSE_WRITER_LOCK_VOLUME'):environment['LAKEHOUSE_WRITER_LOCK_DIR']='/opt/spark/work-dir/locks'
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
        "labels": {"aq.lakehouse.writer": "true"},
    }


def mapped_spark_task(*, task_id: str, commands, pool: str, retries: int = 1):
    """Map one DockerOperator per complete spark-submit command."""
    return DockerOperator.partial(
        task_id=task_id,
        **_spark_operator_kwargs(pool=pool, retries=retries),
    ).expand(command=commands)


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
