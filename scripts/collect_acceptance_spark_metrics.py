#!/usr/bin/env python3
"""Read existing clean-room Spark event logs; do not confuse task and RSS peaks."""
import argparse,json,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
if not a.run.replace('-','').isalnum():raise ValueError('Unsafe run name')
command=['docker','compose','-f','.local/cleanroom-rebuild/compose.json','-p','aq-cleanroom-cleanroom-rebuild','exec','-T','spark-master','python3','-c',
    "import pathlib,sys; root=pathlib.Path('/tmp/aq-acceptance-events')/sys.argv[1]; [print(p.read_text()) for p in sorted(root.glob('local-*')) if p.is_file()]",a.run]
events=subprocess.check_output(command,text=True)
result=dict(run=a.run,task_count=0,executor_run_ms=0,executor_cpu_ns=0,jvm_gc_ms=0,input_bytes=0,input_records=0,output_bytes=0,output_records=0,shuffle_read_bytes=0,shuffle_write_bytes=0,max_task_execution_memory_bytes=0,jobs=[],executor_configuration={},limitations=['Task memory metric is not measured JVM/Python RSS','ecCodes driver reads are reported separately as logical_archive_bytes_scanned','local[1] executes tasks in the driver JVM; standalone Spark worker executor is unused'])
for line in events.splitlines():
    if not line.strip():continue
    e=json.loads(line);kind=e.get('Event')
    if kind=='SparkListenerTaskEnd':
        m=e.get('Task Metrics',{});result['task_count']+=1
        for dest,src in [('executor_run_ms','Executor Run Time'),('executor_cpu_ns','Executor CPU Time'),('jvm_gc_ms','JVM GC Time')]:result[dest]+=m.get(src,0)
        for dest,group,key in [('input_bytes','Input Metrics','Bytes Read'),('input_records','Input Metrics','Records Read'),('output_bytes','Output Metrics','Bytes Written'),('output_records','Output Metrics','Records Written'),('shuffle_write_bytes','Shuffle Write Metrics','Shuffle Bytes Written')]:result[dest]+=m.get(group,{}).get(key,0)
        sr=m.get('Shuffle Read Metrics',{});result['shuffle_read_bytes']+=sr.get('Remote Bytes Read',0)+sr.get('Local Bytes Read',0)
        result['max_task_execution_memory_bytes']=max(result['max_task_execution_memory_bytes'],m.get('Peak Execution Memory',0))
    if kind=='SparkListenerJobStart':result['jobs'].append({'id':e['Job ID'],'start_ms':e['Submission Time']})
    if kind=='SparkListenerJobEnd':
        job=next((j for j in reversed(result['jobs']) if j['id']==e['Job ID']),None)
        if job is not None:job.update(end_ms=e['Completion Time'],status=e['Job Result'])
    if kind=='SparkListenerEnvironmentUpdate':
        result['executor_configuration']={k:v for k,v in e.get('Spark Properties',{}).items() if k in ('spark.master','spark.driver.memory','spark.executor.memory','spark.default.parallelism','spark.sql.shuffle.partitions')}
result['spark_job_wall_ms_sum']=sum(j['end_ms']-j['start_ms'] for j in result['jobs'] if 'end_ms' in j)
a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('jobs','executor_configuration')}))
