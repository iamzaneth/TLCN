"""00:30 Vietnam automatic finalized raw -> dimensional Gold, one activation."""
import os
from datetime import date,timedelta
import pendulum
from airflow import DAG
from airflow.operators.python import PythonOperator
from lakehouse_airflow import check_services,spark_task,mapped_spark_task
from lakehouse_workflows import resolve_daily,acquire_provider,select_plan_list,acquire_build_lease,release_build_lease,APP
from airflow.sensors.python import PythonSensor
from airflow.operators.empty import EmptyOperator
from airflow.utils.task_group import TaskGroup
start=date.fromisoformat(os.getenv('AIRFLOW_SUPABASE_START_DATE','2026-11-05'))
with DAG('supabase_daily_to_gold',schedule='30 0 * * *',start_date=pendulum.datetime(start.year,start.month,start.day,0,30,tz='Asia/Ho_Chi_Minh'),catchup=True,max_active_runs=1,is_paused_upon_creation=True,render_template_as_native_obj=True,default_args={'owner':'lakehouse','retries':2,'retry_delay':timedelta(minutes=5)},tags=['lakehouse','daily']) as dag:
    plan=PythonOperator(task_id='resolve_daily_and_reconciliation_windows',python_callable=resolve_daily)
    services=PythonOperator(task_id='check_services',python_callable=check_services)
    lease=PythonSensor(task_id='acquire_build_lease',python_callable=acquire_build_lease,mode='reschedule',poke_interval=15,timeout=28800,retries=0)
    work=PythonOperator(task_id='plan_source_windows',python_callable=select_plan_list,op_kwargs={'task_id':'resolve_daily_and_reconciliation_windows','key':'work'})
    stage=PythonOperator.partial(task_id='verify_and_stage_finalized_source_inventory',python_callable=acquire_provider,pool='bronze_sync',execution_timeout=timedelta(hours=2)).expand(op_kwargs=work.output)
    from lakehouse_airflow import DockerOperator
    from lakehouse_airflow import _spark_operator_kwargs
    with TaskGroup(group_id='synchronize_geography') as bootstrap:
        previous=None
        for index,name in enumerate(('administrative_bronze','provinces_bronze','administrative_silver','provinces_silver','native_gold')):
            task=DockerOperator(task_id=name,command="{{ ti.xcom_pull(task_ids='resolve_daily_and_reconciliation_windows')['bootstrap_commands']["+str(index)+"] }}",**_spark_operator_kwargs(pool='iceberg_writer',retries=1))
            if previous is not None:previous >> task
            previous=task
    transform=mapped_spark_task(task_id='bronze_silver_dimensions_hourly_daily_periods',commands=stage.output,pool='iceberg_writer')
    publish=DockerOperator(task_id='validate_and_publish',command="{{ ti.xcom_pull(task_ids='resolve_daily_and_reconciliation_windows')['activate'] }}",**_spark_operator_kwargs(pool='iceberg_writer',retries=1))
    plan >> services >> stage
    plan >> work >> stage
    release=PythonOperator(task_id='release_build_lease',python_callable=release_build_lease,trigger_rule='all_done')
    complete=EmptyOperator(task_id='pipeline_complete')
    stage >> lease >> bootstrap
    [stage,bootstrap] >> transform >> publish >> release
    [publish,release] >> complete
