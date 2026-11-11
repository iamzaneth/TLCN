"""Execute the full Python suite with an owned, temporary local PostgreSQL fixture."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--junitxml',default='reports/clean-rebuild/python-with-live.xml');args=p.parse_args()
name='aq-cleanroom-live-tests-'+uuid.uuid4().hex[:8]
identifier=subprocess.check_output(['docker','run','-d','--name',name,'--label','aq.cleanroom.live-test=true',
    '--tmpfs','/var/lib/postgresql/data','-e','POSTGRES_HOST_AUTH_METHOD=trust','-e','POSTGRES_DB=tlcn_live_test',
    '-p','127.0.0.1::5432','postgres:16.6-alpine'],text=True).strip()
try:
    deadline=time.monotonic()+60
    while subprocess.run(['docker','exec',identifier,'pg_isready','-U','postgres','-d','tlcn_live_test'],capture_output=True).returncode:
        if time.monotonic()>deadline:raise TimeoutError('Isolated test PostgreSQL not ready')
        time.sleep(.2)
    details=json.loads(subprocess.check_output(['docker','inspect',identifier]))[0]
    port=details['NetworkSettings']['Ports']['5432/tcp'][0]['HostPort']
    env=dict(os.environ,LIVE_TEST_DATABASE_URL='postgresql://postgres@127.0.0.1:'+port+'/tlcn_live_test?sslmode=disable')
    result=subprocess.run([str(ROOT/'backend/.venv/bin/python'),'-m','pytest','-q',
        '--junitxml='+args.junitxml],cwd=ROOT,env=env)
    raise SystemExit(result.returncode)
finally:
    details=json.loads(subprocess.check_output(['docker','inspect',identifier]))[0]
    assert details['Config']['Labels'].get('aq.cleanroom.live-test')=='true'
    assert details['Name']=='/'+name
    subprocess.run(['docker','rm','-f',identifier],check=True,stdout=subprocess.DEVNULL)
