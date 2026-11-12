"""Manual Landing -> legacy Silver -> current dimensional Gold publication."""
from datetime import timedelta
import pendulum
from airflow import DAG
from airflow.operators.empty import EmptyOperator
from airflow.operators.python import BranchPythonOperator, PythonOperator
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.sensors.python import PythonSensor
from airflow.utils.task_group import TaskGroup
from airflow.utils.trigger_rule import TriggerRule
from lakehouse_airflow import _spark_operator_kwargs, check_services, mapped_spark_task
from lakehouse_workflows import resolve_landing, select_plan_list, acquire_build_lease, release_build_lease

DEFAULT_FULL_RUN_CONF = {
    'publish_gold': True,
    'gold': {
        'dataset_id': '5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f',
        'start_date': '2003-01-01', 'end_date': '2026-01-02',
        'chunk_days': 14, 'allow_validation': False,
    },
}

DOC = """Trigger with empty configuration to process the five populated Landing
 datasets. Bronze and Silver are organized by source, with both reference
 datasets under `reference`. CAMS Silver reads the complete GRIB archive; Gold
 defaults to 14-day chunks between 2003-01-01 and 2026-01-02 (exclusive).
 The `gold` object may override start_date, end_date and chunk_days. Set
 `publish_gold` to false to stop after Silver. Publication uses the current
 dimensional Gold contract and only activates a fully validated build.
"""


def _gold_branch(config):
    return 'publish_native_gold' if config['publish_gold'] else 'no_gold'


def _command(kind, key):
    return "{{ ti.xcom_pull(task_ids='validate_run')['" + kind + "_by_source']['" + key + "'] }}"


def _task(task_id, kind, key):
    kwargs = _spark_operator_kwargs(pool='iceberg_writer', retries=1)
    if kind == 'silver' and key == 'cams':
        kwargs['execution_timeout'] = timedelta(hours=72)
    return DockerOperator(task_id=task_id, command=_command(kind, key), **kwargs)


with DAG(
    dag_id='landing_batch_to_gold', description='Landing through legacy Silver and current Gold',
    doc_md=DOC, schedule=None, start_date=pendulum.datetime(2026, 1, 1, tz='Asia/Ho_Chi_Minh'),
    catchup=False, max_active_runs=1, render_template_as_native_obj=True,
    default_args={'owner':'lakehouse', 'retries':0}, tags=['lakehouse','landing','batch'],
) as dag:
    validate = PythonOperator(task_id='validate_run', python_callable=resolve_landing,
                              op_kwargs={'defaults': DEFAULT_FULL_RUN_CONF})
    services = PythonOperator(task_id='check_lakehouse_services', python_callable=check_services,
                              retries=2, retry_delay=timedelta(minutes=2))
    lease = PythonSensor(task_id='acquire_build_lease', python_callable=acquire_build_lease,
                         mode='reschedule', poke_interval=15, timeout=28800, retries=0)
    with TaskGroup(group_id='landing_to_bronze'):
        bronze = {key:_task('climate_trace' if key=='emissions' else key,'bronze',key) for key in ('cams','emissions','waqi')}
        with TaskGroup(group_id='reference'):
            bronze['reference_admin'] = _task('administrative_divisions','bronze','reference_admin')
            bronze['geography'] = _task('vietnamese_provinces_database','bronze','geography')
    with TaskGroup(group_id='bronze_to_silver'):
        silver = {key:_task('climate_trace' if key=='emissions' else key,'silver',key) for key in ('cams','emissions','waqi')}
        with TaskGroup(group_id='reference'):
            silver['reference_admin'] = _task('administrative_divisions','silver','reference_admin')
            silver['geography'] = _task('vietnamese_provinces_database','silver','geography')
    all_silver = EmptyOperator(task_id='all_silver_complete')
    choose = BranchPythonOperator(task_id='choose_gold_path', python_callable=_gold_branch,
                                  op_kwargs={'config':"{{ ti.xcom_pull(task_ids='validate_run') }}"})
    no_gold = EmptyOperator(task_id='no_gold')
    native = DockerOperator(task_id='publish_native_gold',
        command="{{ ti.xcom_pull(task_ids='validate_run')['static'] }}",
        **_spark_operator_kwargs(pool='iceberg_writer',retries=1))
    windows_plan = PythonOperator(task_id='build_cams_gold_commands', python_callable=select_plan_list,
        op_kwargs={'task_id':'validate_run','key':'windows'})
    windows = mapped_spark_task(task_id='publish_cams_gold_chunks', commands=windows_plan.output,
                                pool='iceberg_writer')
    publish = DockerOperator(task_id='validate_and_publish',
        command="{{ ti.xcom_pull(task_ids='validate_run')['activate'] }}",
        **_spark_operator_kwargs(pool='iceberg_writer',retries=1))
    release = PythonOperator(task_id='release_build_lease', python_callable=release_build_lease,
                             trigger_rule=TriggerRule.ALL_DONE)
    complete = EmptyOperator(task_id='landing_pipeline_complete',
                             trigger_rule=TriggerRule.NONE_FAILED_MIN_ONE_SUCCESS)

    validate >> services >> lease >> list(bronze.values())
    for key in bronze:
        bronze[key] >> silver[key] >> all_silver
    silver['reference_admin'] >> silver['geography']
    all_silver >> choose >> [no_gold, native]
    native >> windows_plan >> windows >> publish
    [no_gold,publish] >> release
    [no_gold,publish,release] >> complete
