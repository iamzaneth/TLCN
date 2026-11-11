"""Read-only real-Airflow planning checks. Pipe into scheduler Python."""
import sys,json
from types import SimpleNamespace
import pendulum
sys.path.insert(0,'/opt/airflow/dags')
from lakehouse_workflows import resolve_daily,landing_plan
from supabase_daily_to_gold import dag as daily
from landing_batch_to_gold import dag as landing

def plan(end,conf=None):
    return resolve_daily(dag_run=SimpleNamespace(dag_id='supabase_daily_to_gold',run_id='plan-test',conf=conf or {}),data_interval_end=pendulum.parse(end))
assert daily.schedule_interval=='30 0 * * *' and daily.catchup and str(daily.timezone)=='Asia/Ho_Chi_Minh'
assert daily.max_active_runs==1 and landing.max_active_runs==1 and landing.schedule_interval is None
first=plan('2026-11-05T17:30:00Z');assert first['window']['business_date']=='2026-11-05' and len(first['work'])==2
assert {w['start'] for w in first['work']}=={'2026-11-05'}
midnight=plan('2026-11-05T17:00:00Z');assert midnight['window']['business_date']=='2026-11-05'
monday=plan('2026-11-09T17:30:00Z');assert len(monday['work'])==10 and min(w['start'] for w in monday['work'])=='2026-11-05'
leap=plan('2026-11-05T17:30:00Z',{'business_date':'2024-02-29','reconcile_days':1,'sources':['waqi']});assert leap['work'][0]['end']=='2024-03-01'
for conf in ({'reconcile_days':0},{'mode':'unsafe'},{'sources':['unknown']},{'staged_root':'/tmp/escape'}):
    try:plan('2026-11-05T17:30:00Z',conf)
    except ValueError:pass
    else:raise AssertionError(conf)
chunks=landing_plan(dict(sources=['cams'],start_date='2024-02-28',end_date='2024-03-02',chunk_days=1),'a'*64)
assert len(chunks['windows'])==3 and chunks['windows'][1][chunks['windows'][1].index('--start')+1]=='2024-02-29'
preview=landing_plan(dict(sources=['geography'],publish_gold=False),'a'*64);assert '--validate-only' in preview['activate']
print(json.dumps(dict(status='passed',cases=['actual schedules/timezone/catchup','first scheduled day','local midnight','Monday bounded reconciliation','leap/manual source','reject invalid scopes/paths','Landing leap chunks','nonactivating preview'])))
