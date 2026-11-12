"""Run exactly one bounded timing application; retain all data and observations."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time
from lakehouse_ops import cli_build_lease,metadata_sql
from run_legacy_acceptance import validate_plan


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cams-only',action='store_true')
    p.add_argument('--threads',type=int,choices=(1,4),default=1)
    p.add_argument('--shuffle-partitions',type=int,choices=(2,4,8),default=2)
    a=p.parse_args();plan=validate_plan(a.plan.resolve());days=plan.get('benchmark_days')
    if days not in (14,28) or not plan['fixture'].startswith('real static sources;'):
        raise ValueError('Use a fresh real-static 14/28-day timing plan')
    a.output.mkdir(parents=True,exist_ok=False)
    c=['docker','compose','-f',plan['compose'],'-p',plan['project']]
    app='/opt/spark/work-dir/jobs/lakehouse/tests/legacy_timing_sample.py'
    samples=[];error=None;status='FAIL';measurement=None;wall=None
    try:
        with (a.output/'infrastructure.log').open('w') as stream:
            subprocess.run(c+['up','-d','--no-build','--wait','--wait-timeout','300'],stdout=stream,stderr=subprocess.STDOUT,check=True)
        busy=metadata_sql(c,"SELECT val FROM variable WHERE key='aq_active_build'; SELECT run_id FROM dag_run WHERE state IN ('running','queued');")
        if busy.strip():raise ValueError('Existing writer; do not touch its state')
        with cli_build_lease(c):
            command=c+['exec','-T','-e','AQ_CLI_WRITER_TOKEN','-e','AQ_LEGACY_ACCEPTANCE_PROJECT='+plan['project'],
                '-e','AQ_TIMING_THREADS='+str(a.threads),
                '-e','AQ_TIMING_SHUFFLE_PARTITIONS='+str(a.shuffle_partitions),
                '-e','PYTHONPATH=/opt/spark/work-dir/jobs/lakehouse','spark-master','/opt/spark/bin/spark-submit',
                '--master','local['+str(a.threads)+']','--driver-memory','2g',app,'--days',str(days)]
            if a.cams_only:command.append('--cams-only')
            receipt=a.plan.parent/'timing-job-started.json'
            with receipt.open('x') as stream:json.dump(dict(days=days,threads=a.threads,shuffle_partitions=a.shuffle_partitions,started=datetime.now(timezone.utc).isoformat()),stream)
            started=time.monotonic()
            with (a.output/'execution.log').open('w') as stream:
                process=subprocess.Popen(command,stdout=stream,stderr=subprocess.STDOUT)
                while process.poll() is None:
                    stats=subprocess.run(['docker','stats','--no-stream','--format','{{json .}}',plan['project']+'-spark-master-1'],capture_output=True,text=True)
                    if stats.returncode==0:
                        samples.append(dict(elapsed_seconds=time.monotonic()-started,containers=[json.loads(l) for l in stats.stdout.splitlines()]))
                    time.sleep(2)
                code=process.wait();wall=time.monotonic()-started
            text=(a.output/'execution.log').read_text()
            completed=[json.loads(l.split(' ',1)[1]) for l in text.splitlines() if l.startswith('AQ_TIMING_COMPLETE ')]
            if code or len(completed)!=1:raise RuntimeError('Timing application failed; inspect execution.log and partial stages')
            measurement=completed[0];status='PASS'
    except Exception as exc:error=str(exc)
    finally:
        log=a.output/'execution.log'
        stages=[json.loads(l.split(' ',1)[1]) for l in log.read_text().splitlines() if l.startswith('AQ_TIMING_STAGE ')] if log.exists() else []
        result=dict(status=status,error=error,days=days,cams_only=a.cams_only,threads=a.threads,shuffle_partitions=a.shuffle_partitions,project=plan['project'],plan=str(a.plan.resolve()),
            spark_applications=1 if wall is not None else 0,wall_seconds=wall,measurement=measurement,
            completed_stages=stages,resource_measurement='3-4 second sampled whole spark-master container; includes infrastructure baseline, not exact process peak',
            samples=samples,retained=True,production_modified=False)
        (a.output/'result.json').write_text(json.dumps(result,indent=2)+'\n')
        lines=['# Bounded Landing → Gold timing','',f'Result: **{status}**. Sample: {days} Gold days.','',
            '| Stage | Seconds |','| --- | ---: |']
        lines += ['| '+r['stage']+' | '+str(round(r['seconds'],2))+' |' for r in stages]
        lines+=['','See result.json, execution.log and infrastructure.log. All volumes/data are retained.','']
        (a.output/'report.md').write_text('\n'.join(lines))
        print(a.output/'report.md',flush=True)
        # Stop only after the shared lease proves that the application exited.
        try:
            busy=metadata_sql(c,"SELECT val FROM variable WHERE key='aq_active_build'; SELECT run_id FROM dag_run WHERE state IN ('running','queued');")
            if not busy.strip():
                with (a.output/'stop.log').open('w') as stream:subprocess.run(c+['stop','--timeout','10'],stdout=stream,stderr=subprocess.STDOUT,check=True)
        except Exception as exc:print('State retained; inspect before recovery: '+str(exc),flush=True)
    return 0 if status=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
