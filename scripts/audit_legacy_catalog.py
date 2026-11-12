"""Audit an already running retained catalog without bootstrapping or writing it.

Credentials remain in the child environment, never in argv or the report.
Both MinIO and Nessie must already belong to the selected Compose project.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--compose',type=Path,required=True)
    p.add_argument('--project',required=True)
    p.add_argument('--frozen-root',type=Path,required=True)
    a=p.parse_args();base=a.frozen_root.resolve()
    config=json.loads(a.compose.read_text())
    if config['name']!=a.project:raise ValueError('Compose project identity mismatch')
    network=config['networks']['lakehouse-net']['name']
    if not network.startswith(a.project+'-'):raise ValueError('Catalog network is not project scoped')
    cmd=['docker','compose','-f',str(a.compose.resolve()),'-p',a.project]
    for service in ('minio','nessie'):
        cid=subprocess.check_output(cmd+['ps','-q',service],text=True).strip()
        if not cid:raise ValueError('Catalog service must already be running: '+service)
        info=json.loads(subprocess.check_output(['docker','inspect',cid]))[0]
        if info['Config']['Labels'].get('com.docker.compose.project')!=a.project or network not in info['NetworkSettings']['Networks']:
            raise ValueError('Catalog service ownership/network mismatch')
    credentials=config['services']['minio']['environment']
    env=dict(os.environ,MINIO_ROOT_USER=credentials['MINIO_ROOT_USER'],MINIO_ROOT_PASSWORD=credentials['MINIO_ROOT_PASSWORD'],
             AWS_REGION='us-east-1',AWS_DEFAULT_REGION='us-east-1')
    image=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}','air-quality-spark:3.5.4-iceberg-1.7.1'],text=True).strip()
    output=ROOT/'reports/legacy-catalog-audit'/(a.project+'-'+uuid4().hex[:8]);output.mkdir(parents=True)
    command=['docker','run','--rm','--pull','never','--network',network,
        '--mount','type=bind,src='+str(base/'jobs')+',dst=/opt/spark/work-dir/jobs,readonly',
        '--mount','type=bind,src='+str(base/'config')+',dst=/opt/spark/conf,readonly',
        '-e','MINIO_ROOT_USER','-e','MINIO_ROOT_PASSWORD','-e','AWS_REGION','-e','AWS_DEFAULT_REGION',
        '-e','LAKEHOUSE_READ_ONLY_AUDIT=1',
        '-e','PYTHONPATH=/opt/spark/work-dir/jobs/lakehouse',
        '--entrypoint','/opt/spark/bin/spark-submit',image,'--master','local[1]',
        '/opt/spark/work-dir/jobs/lakehouse/legacy_schema_audit.py']
    with (output/'execution.log').open('w') as stream:
        result=subprocess.run(command,env=env,stdout=stream,stderr=subprocess.STDOUT)
    audits=[json.loads(line.split('AQ_LEGACY_SCHEMA_AUDIT ',1)[1]) for line in (output/'execution.log').read_text().splitlines() if 'AQ_LEGACY_SCHEMA_AUDIT ' in line]
    if result.returncode or len(audits)!=1:raise RuntimeError('Read-only catalog audit failed; inspect '+str(output/'execution.log'))
    report=dict(project=a.project,catalog_mutated=False,assessment=audits[0])
    (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    (output/'report.md').write_text('# Retained catalog audit\n\nProject: `'+a.project+'`. Read-only assessment completed.\n\n'+
        'Ready for ingestion: `'+str(audits[0]['ready_for_ingest'])+'`. No migration or write probe was performed.\n\n'+
        'Evidence: [result](result.json), [log](execution.log).\n')
    print(str(output/'report.md'))


if __name__=='__main__':main()
