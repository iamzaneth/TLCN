"""Manual CAMS-only rebuild using existing Silver, with versioned Gold publication."""
from datetime import timedelta
import pendulum
from airflow import DAG
from airflow.operators.python import PythonOperator, BranchPythonOperator
from airflow.operators.empty import EmptyOperator
from airflow.utils.trigger_rule import TriggerRule
from lakehouse_airflow import check_services, mapped_spark_task, spark_command, spark_task, inspect_cams_silver, check_cams_chunk_coverage
from lakehouse_config import resolve_gold_only_conf

DEFAULT_CONF = {
    'schema': 'gold',
    'dataset_id': '5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f',
    'chunk_days': 14,
    'reset_cams': True,
}
CONTRACT = '/opt/spark/work-dir/lakehouse/gold/contracts/cams-eac4-hourly-model-v2.json'


def validate_run(**context):
    dag_run = context.get('dag_run')
    supplied = dag_run.conf if dag_run else {}
    if supplied is not None and not isinstance(supplied, dict):
        raise ValueError('Gold configuration must be a JSON object')
    config = dict(DEFAULT_CONF)
    config.update(supplied or {})
    scope = inspect_cams_silver(config.get('dataset_id'))
    result = resolve_gold_only_conf(supplied, defaults=DEFAULT_CONF,
        first_utc=scope['first_utc'], last_utc=scope['last_utc'])
    from airflow.configuration import conf as airflow_conf
    from airflow.models import Pool
    from airflow.utils.session import create_session
    if len(result['chunks']) > airflow_conf.getint('core','max_map_length'):
        raise ValueError('Requested scope exceeds the installed Airflow mapping limit; reset is blocked')
    with create_session() as session:
        pool=session.query(Pool).filter(Pool.pool=='iceberg_writer').one_or_none()
        if pool is None or pool.slots!=1:
            raise ValueError('iceberg_writer must exist with exactly one slot; reset is blocked')
    result['silver_scope'] = scope
    check_cams_chunk_coverage(result)
    return result


def reset_branch(config):
    return 'reset_cams_current' if config['reset_cams'] else 'keep_current'


def build_commands(config):
    return [spark_command(
        application='/opt/spark/work-dir/jobs/gold/run.py',
        application_args=['--schema', config['schema'], '--channel', 'air_quality',
                          '--silver-schema', 'silver', '--adapter', 'cams',
                          '--contract', CONTRACT, '--dataset-id', config['dataset_id'],
                          '--start-date', chunk['start_date'], '--end-date', chunk['end_date'],
                          '--expected-cams-snapshot', str(config['silver_scope']['cube_snapshot_id'])],
        driver_memory='2g') for chunk in config['chunks']]


with DAG(
    dag_id='silver_cams_to_gold',
    description='Rebuild CAMS Gold from existing Silver; explicit model AQI contract; no upstream ingestion',
    doc_md='''
Manual CAMS-only Gold run. Empty/default Trigger config targets gold, discovers
ALL successful hourly CAMS data in the current Silver snapshot and defaults to
reset_cams=true. It removes current CAMS rows/publication declarations, then
rebuilds the entire discovered scope in 14-day chunks. WAQI/Climate TRACE stay
intact. No Landing/Bronze/Silver job, snapshot expiration or file purge is run.
Source dataset/version/20-variable mapping and actual Spark/S3 access are checked
BEFORE reset. Every chunk checks the planned CAMS snapshot before writing.
Override reset_cams=false to retain current releases. Provide both start_date and
end_date to choose a subset; bounds are VN local dates, end exclusive. A reset
still removes ALL CAMS in the selected namespace, even for a subset rebuild.
Use schema=gold_test_* for smoke tests. The model method is v2 with six pollutants.
All writers use the single-slot iceberg_writer pool. Keep external host/Silver
writers idle. Final daily serving projection remains a reference concentration
projection; model AQI is separately materialized. See AIRFLOW_REBUILD.md.
''',
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz='Asia/Ho_Chi_Minh'),
    catchup=False,
    is_paused_upon_creation=True,
    max_active_runs=1,
    max_active_tasks=1,
    render_template_as_native_obj=True,
    default_args={'owner': 'lakehouse', 'retries': 0},
    tags=['lakehouse', 'gold', 'cams', 'silver-only'],
) as dag:
    validate = PythonOperator(task_id='validate_run', python_callable=validate_run)
    services = PythonOperator(task_id='check_lakehouse_services', python_callable=check_services,
                              retries=2, retry_delay=timedelta(minutes=2))
    preflight = spark_task(task_id='verify_silver_inputs',
        application='/opt/spark/work-dir/jobs/gold/check_cams_inputs.py',
        application_args=['--dataset-id=' + "{{ ti.xcom_pull(task_ids='validate_run')['dataset_id'] }}",
                          '--expected-cams-snapshot=' + "{{ ti.xcom_pull(task_ids='validate_run')['silver_scope']['cube_snapshot_id'] }}",
                          '--gold-schema=' + "{{ ti.xcom_pull(task_ids='validate_run')['schema'] }}"],
        driver_memory='2g',pool='iceberg_writer',retries=0)
    choose = BranchPythonOperator(task_id='choose_reset', python_callable=reset_branch,
        op_kwargs={'config': "{{ ti.xcom_pull(task_ids='validate_run') }}"})
    keep = EmptyOperator(task_id='keep_current')
    reset = spark_task(task_id='reset_cams_current',
        application='/opt/spark/work-dir/jobs/gold/reset_cams.py',
        application_args=['--schema', "{{ ti.xcom_pull(task_ids='validate_run')['schema'] }}", '--apply'],
        driver_memory='2g',pool='iceberg_writer',retries=0)
    commands = PythonOperator(task_id='build_commands',
                              trigger_rule=TriggerRule.NONE_FAILED_MIN_ONE_SUCCESS, python_callable=build_commands,
                              op_kwargs={'config': "{{ ti.xcom_pull(task_ids='validate_run') }}"})
    builds = mapped_spark_task(task_id='publish_cams_gold_chunks', commands=commands.output,
                               pool='iceberg_writer')
    projection = spark_task(
        task_id='refresh_daily_serving',
        application='/opt/spark/work-dir/jobs/gold/historical_projection.py',
        application_args=['--schema', "{{ ti.xcom_pull(task_ids='validate_run')['schema'] }}",
                          '--channel', 'air_quality'],
        driver_memory='2g', pool='iceberg_writer')
    services >> validate >> preflight >> choose
    choose >> [keep,reset]
    [keep,reset] >> commands >> builds >> projection
