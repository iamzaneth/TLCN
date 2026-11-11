#!/usr/bin/env python3
"""Bounded clean-room container observations; these are not process peak RSS."""
import argparse,datetime,json,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--seconds',type=int,default=1800);args=p.parse_args()
if not 1<=args.seconds<=3600:raise ValueError('Bounded observation duration required')
start=time.monotonic();samples=[]
containers=['aq-cleanroom-cleanroom-rebuild-'+s+'-1' for s in ('spark-master','spark-worker','minio','trino')]
try:
    while time.monotonic()-start<args.seconds:
        raw=subprocess.check_output(['docker','stats','--no-stream','--format','{{json .}}',*containers],text=True)
        sample=dict(at=datetime.datetime.now(datetime.timezone.utc).isoformat(),elapsed_seconds=time.monotonic()-start,containers=[json.loads(l) for l in raw.splitlines()])
        samples.append(sample)
        args.output.write_text(json.dumps(dict(measurement='periodic container observations, not exact JVM/executor/Python peaks',sample_interval_seconds=10,samples=samples),indent=2)+'\n')
        time.sleep(10)
finally:print(json.dumps(dict(samples=len(samples),output=str(args.output))))
