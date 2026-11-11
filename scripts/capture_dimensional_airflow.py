"""Run with docker compose exec -T airflow-scheduler python < this file.

Read-only Airflow metadata evidence; does not clear, retry or change any run.
"""
import json
from airflow.models import DagModel,DagRun,TaskInstance,Variable
from airflow.utils.session import create_session
with create_session() as session:
    dags=session.query(DagModel).filter(DagModel.dag_id.in_(['landing_batch_to_gold','supabase_daily_to_gold'])).all()
    runs=session.query(DagRun).filter(DagRun.dag_id.in_(['landing_batch_to_gold','supabase_daily_to_gold'])).order_by(DagRun.id).all()
    evidence={'dags':[dict(dag_id=d.dag_id,active=d.is_active,paused=d.is_paused) for d in dags],'runs':[],'build_lease':Variable.get('aq_active_build',default_var=None)}
    for run in runs:
        tasks=session.query(TaskInstance).filter_by(dag_id=run.dag_id,run_id=run.run_id).all()
        evidence['runs'].append(dict(dag_id=run.dag_id,run_id=run.run_id,state=run.state,start=run.start_date,end=run.end_date,interval_start=run.data_interval_start,interval_end=run.data_interval_end,conf=run.conf,seconds=(run.end_date-run.start_date).total_seconds() if run.end_date and run.start_date else None,tasks=[dict(task=t.task_id,map_index=t.map_index,state=t.state,try_number=t.try_number,start=t.start_date,end=t.end_date,seconds=t.duration) for t in tasks]))
print(json.dumps(evidence,indent=2,default=str))
