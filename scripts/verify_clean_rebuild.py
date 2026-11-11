#!/usr/bin/env python3
"""Run read-only canonical Spark verification in an explicitly selected stack."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--compose',type=Path,required=True)
    p.add_argument('--project',required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    result=subprocess.run(['docker','compose','-f',str(args.compose.resolve()),'-p',args.project,
        'exec','-T','spark-master','/opt/spark/bin/spark-submit','--master','local[1]',
        '/opt/spark/work-dir/jobs/lakehouse/verify.py'],cwd=ROOT,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'verification.log').write_text(result.stderr+'\n'+result.stdout)
    lines=[s.removeprefix('AQ_REBUILD_VERIFIED ') for s in result.stdout.splitlines() if s.startswith('AQ_REBUILD_VERIFIED ')]
    if result.returncode or len(lines)!=1:
        (args.output/'SUMMARY.md').write_text('NOT READY — verification failed. Inspect verification.log.\n')
        sys.exit(1)
    (args.output/'verification.json').write_text(lines[0]+'\n')
    (args.output/'SUMMARY.md').write_text('Canonical pinned data validation passed. API, browser, source-equivalence and retirement-review gates require separate evidence.\n')
    print(lines[0])
