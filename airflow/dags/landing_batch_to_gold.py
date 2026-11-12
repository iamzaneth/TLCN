"""Original Landing workflow, dimensional: all layers in one coordinated build."""
from datetime import timedelta
import pendulum
from airflow import DAG
from airflow.models.param import Param
from airflow.operators.python import PythonOperator
from lakehouse_airflow import mapped_spark_task,spark_task,check_services,_spark_operator_kwargs
from airflow.providers.docker.operators.docker import DockerOperator
from lakehouse_workflows import resolve_landing,select_plan_list,acquire_build_lease,release_build_lease,APP
from airflow.sensors.python import PythonSensor
from airflow.operators.empty import EmptyOperator

# Original UI default range/source identity, retained for existing trigger clients.
DEFAULT_FULL_RUN_CONF={'publish_gold':True,'gold':{'dataset_id':'5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f','start_date':'2003-01-01','end_date':'2026-01-02','chunk_days':14,'allow_validation':False}}

with DAG('landing_batch_to_gold',schedule=None,start_date=pendulum.datetime(2026,1,1,tz='Asia/Ho_Chi_Minh'),catchup=False,max_active_runs=1,render_template_as_native_obj=True,default_args={'owner':'lakehouse','retries':1,'retry_delay':timedelta(minutes=2)},tags=['lakehouse','historical'],params={
    'period_type':Param('date_range',type='string',enum=['date_range','month','year'],title='Khoảng thời gian CAMS',description='date_range: nhập hai ngày; month: nhập năm và tháng; year: chỉ nhập năm.'),
    'year':Param(None,type=['null','integer'],minimum=1,maximum=9998,title='Năm',description='Nhập năm khi chọn tháng hoặc năm.'),
    'month':Param(None,type=['null','integer'],minimum=1,maximum=12,title='Tháng',description='Nhập tháng 1–12 khi chọn tháng; để trống khi chọn năm.'),
    'start_date':Param('',type=['null','string'],title='Từ ngày (YYYY-MM-DD)',description='Chỉ dùng với date_range. Ví dụ 2025-01-01; để trống khi chọn month/year.'),
    'end_date':Param('',type=['null','string'],title='Đến trước ngày (YYYY-MM-DD)',description='Chỉ dùng với date_range. Ví dụ 2025-01-02; để trống khi chọn month/year.'),
}) as dag:
    plan=PythonOperator(task_id='discover_inventory_and_plan',python_callable=resolve_landing)
    services=PythonOperator(task_id='check_services',python_callable=check_services)
    lease=PythonSensor(task_id='acquire_build_lease',python_callable=acquire_build_lease,mode='reschedule',poke_interval=15,timeout=28800,retries=0)
    dated_plan=PythonOperator(task_id='plan_cams_chunks',python_callable=select_plan_list,op_kwargs={'task_id':'discover_inventory_and_plan','key':'windows'})
    bronze_plan=PythonOperator(task_id='plan_cams_bronze_chunks',python_callable=select_plan_list,op_kwargs={'task_id':'discover_inventory_and_plan','key':'all_bronze'})
    silver_plan=PythonOperator(task_id='plan_cams_silver_chunks',python_callable=select_plan_list,op_kwargs={'task_id':'discover_inventory_and_plan','key':'all_silver'})
    static=DockerOperator(task_id='static_gold_dimensions_facts',command="{{ ti.xcom_pull(task_ids='discover_inventory_and_plan')['static'] }}",**_spark_operator_kwargs(pool='iceberg_writer',retries=1))
    bronze=mapped_spark_task(task_id='sources_bronze',commands=bronze_plan.output,pool='iceberg_writer')
    silver=DockerOperator.partial(task_id='sources_silver',**{**_spark_operator_kwargs(pool='iceberg_writer',retries=1),'execution_timeout':timedelta(hours=72)}).expand(command=silver_plan.output)
    windows=mapped_spark_task(task_id='cams_gold_dimensions_facts_periods',commands=dated_plan.output,pool='iceberg_writer')
    publish=DockerOperator(task_id='validate_and_publish',command="{{ ti.xcom_pull(task_ids='discover_inventory_and_plan')['activate'] }}",**_spark_operator_kwargs(pool='iceberg_writer',retries=1))
    release=PythonOperator(task_id='release_build_lease',python_callable=release_build_lease,trigger_rule='all_done')
    complete=EmptyOperator(task_id='pipeline_complete')
    plan >> services >> lease >> bronze >> silver >> static >> windows >> publish >> release
    lease >> static
    static.trigger_rule='none_failed_min_one_success'
    plan >> bronze_plan >> bronze
    plan >> silver_plan >> silver
    plan >> dated_plan >> windows
    # Empty CAMS maps are valid for source-specific static imports.
    publish.trigger_rule='none_failed_min_one_success'
    static >> publish
    [publish,release] >> complete
