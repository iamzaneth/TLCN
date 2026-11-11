"""Shared local Compose/Spark runner for opt-in Gold integration scenarios."""
from pathlib import Path
import subprocess
import time

BASE=['docker','compose','exec','-T','spark-master','/opt/spark/bin/spark-submit','--master','local[1]','--driver-memory','2g']


ROOT='/opt/spark/work-dir/jobs/gold/'


def output_path(name):
    path = Path('reports/gold') / name
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def run(name,job,args=(),expect=0):
    start=time.monotonic()
    log=output_path(name+'.log')
    with log.open('w') as output:
        result=subprocess.run(BASE+[ROOT+job]+list(args),stdout=output,stderr=subprocess.STDOUT)
    if expect==0 and result.returncode!=0 or expect!=0 and result.returncode==0:
        raise AssertionError((name,result.returncode,log.read_text()[-2500:]))
    markers=[line for line in log.read_text().splitlines() if line.startswith('GOLD_')]
    return dict(seconds=round(time.monotonic()-start,3),exit_code=result.returncode,markers=markers)
