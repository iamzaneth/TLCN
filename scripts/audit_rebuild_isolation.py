"""Read-only inspect of persistence and isolation; no resolved environment output."""
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
projects=['air-quality-lakehouse','aq-cleanroom-cleanroom-rebuild']
report={}
for project in projects:
    ids=subprocess.check_output(['docker','ps','-aq','--filter','label=com.docker.compose.project='+project],text=True).split()
    containers=json.loads(subprocess.check_output(['docker','inspect',*ids])) if ids else []
    entries=[]
    for c in containers:
        service=c['Config']['Labels']['com.docker.compose.service']
        mounts=[]
        for m in c['Mounts']:
            source=m['Source'];volume=None
            if m['Type']=='volume':
                volume=json.loads(subprocess.check_output(['docker','volume','inspect',m['Name']]))[0]
                source=volume.get('Options',{}).get('device',source) if volume.get('Options') else source
            category='operational_state'
            if 'landing' in m['Destination']:category='immutable_original_source'
            elif 'supabase' in m['Destination'] or 'provider-staging' in m['Destination']:category='frozen_cloud_source_or_staging'
            elif service=='minio':category='mixed_bronze_iceberg_requires_preservation_manifest'
            elif service=='nessie':category='reconstructible_catalog'
            elif 'jobs' in m['Destination'] or 'conf' in m['Destination'] or 'dags' in m['Destination']:category='version_controlled_definition'
            mounts.append(dict(type=m['Type'],name=m.get('Name'),source=source,target=m['Destination'],writable=m['RW'],
                               category=category,destroyed_by_down_v=m['Type']=='volume' and not (volume or {}).get('Options'),
                               restore='source inventory + canonical bootstrap/processing' if category.startswith('reconstructible') or service=='minio' else 'host source / version control / operational backup',
                               initialization=('PostgreSQL entrypoint + airflow db migrate/pools/users' if service=='postgres' else 'Nessie RocksDB initializes empty; canonical bootstrap recreates namespaces/tables' if service=='nessie' else 'init-minio.sh + immutable source archival + canonical Iceberg writes' if service=='minio' else 'version-controlled bind source or image-owned empty operational directory'),
                               permissions='container service UID; source mounts require read access',cleanroom_participant=project.startswith('aq-cleanroom')))
        entries.append(dict(service=service,container=c['Name'].lstrip('/'),networks=sorted(c['NetworkSettings']['Networks']),mounts=mounts))
    report[project]=entries
main_mounts={m['source']:m for c in report[projects[0]] for m in c['mounts']}
shared=[];unsafe=[]
for c in report[projects[1]]:
    for m in c['mounts']:
        if m['source'] in main_mounts:
            shared.append(dict(service=c['service'],**m))
            if m['writable']:unsafe.append(dict(service=c['service'],**m))
report['shared_mounts']=shared;report['shared_writable_mounts']=unsafe
report['control_plane']='Both socket proxies access the same Docker daemon. This is privileged local orchestration, not a security sandbox. DockerOperator resource names and networks are independently scoped.'
report['data_isolation_passed']=not unsafe
out=ROOT/'reports/clean-rebuild/isolation.json';out.write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(dict(data_isolation_passed=not unsafe,shared_mounts=len(shared),shared_writable_mounts=len(unsafe))))
if unsafe:raise SystemExit(1)
