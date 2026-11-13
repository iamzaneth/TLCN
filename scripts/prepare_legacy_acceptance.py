"""Prepare a retained five-source clean room; never starts or triggers a DAG.

Uses synthetic CSV/reference/provider fixtures and the first 48 messages of
each real CAMS GRIB. All executable definitions are frozen in the output.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
from datetime import date,timedelta
from uuid import uuid4
from legacy_acceptance_image import task_image_alias

ROOT=Path(__file__).resolve().parents[1]


def reference_fixtures(landing):
    base=landing/'reference/vietnamese-provinces-database'
    def write(relative,value):
        path=base/relative;path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(value,ensure_ascii=False))
    def unit(code,kind,parent=None):
        value=dict(Code=code,Name='Name '+code,NameEn='Name '+code,FullName='Full '+code,
                   FullNameEn='Full '+code,CodeName='code_'+code,AdministrativeUnitShortName=kind,
                   PostalCodePrefix='10000',PostalCode='10000')
        if parent is not None:value['ProvinceCode']=parent
        return value
    def shape(code):
        index=int(code[-2:]);x=103+(index%8)*.5;y=9+(index//8)
        return dict(type='FeatureCollection',features=[dict(type='Feature',properties={'code':code},
            geometry=dict(type='Polygon',coordinates=[[[x,y],[x+.4,y],[x+.4,y+.4],[x,y+.4],[x,y]]]))])
    provinces=[]
    for i in range(34):
        code=str(i).zfill(2);province=unit(code,'province');province['Wards']=[]
        if i<2:
            ward='w'+code;province['Wards']=[unit(ward,'ward',code)]
            island=('hoang_sa','truong_sa')[i]
            write('json/geojson/'+code+'_province/wards/'+ward+'_'+island+'.geojson',shape(ward))
        provinces.append(province)
        write('json/geojson/'+code+'_province/'+code+'_province.geojson',shape(code))
    write('json/vn_provinces_metadata.json',dict(GeneratedAt='2025-01-01T00:00:00Z',DatasetVersion='v1'))
    write('json/full_json_generated_data_vn_units.json',provinces)
    base=landing/'reference/vietnam_administrative_divisions'
    def open_unit(code,level,parent):
        return dict(id=code,code={'id':code},level=level,level_name={'local':'unit'},
                    name={'local':'Name '+code,'en':'Name '+code,'slug':'s'+code},zip_codes=['10000'],parent=parent)
    write('metadata/source.json',dict(snapshot_date='2024-01-01',git_commit='acceptance',source_url='https://example.invalid'))
    write('all-province.json',[open_unit('00',1,None)])
    write('all-ward.json',[open_unit('w00',2,{'id':'00'})])


def prepare(output,benchmark_days=None,real_static=False):
    if output.parent!=ROOT/'.local' or not re.fullmatch('cleanroom-legacy-[a-z0-9-]+',output.name):
        raise ValueError('Use a fresh .local/cleanroom-legacy-<name> directory inside this repo')
    if output.exists():raise ValueError('Output exists; retain it and choose a new directory')
    project='aq-legacy-acceptance-'+uuid4().hex[:10]
    output.mkdir(parents=True,mode=0o700)
    landing=output/'landing';providers=output/'supabase-sync'
    landing.mkdir();providers.mkdir();(providers/'daily').mkdir()
    (providers/'daily').chmod(0o777)
    for name in ('jobs','config'):
        shutil.copytree(ROOT/'spark'/name,output/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    shutil.copytree(ROOT/'airflow/dags',output/'dags',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    shutil.copytree(ROOT/'backend/app',output/'backend/app',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    if real_static:
        for relative in ('reference/vietnamese-provinces-database','reference/vietnam_administrative_divisions',
                         'waqi/historical','climate_trace/climate_trace_vietnam'):
            shutil.copytree(ROOT/'data/landing'/relative,landing/relative)
    else:
        reference_fixtures(landing)
        waqi=landing/'waqi/historical/Hanoi.csv';waqi.parent.mkdir(parents=True)
        waqi.write_text('date,pm25,aqi\n2024/2/28,42,51\n2024/2/29,35,45\n2024/3/1,30,40\n')
        emissions=landing/'climate_trace/climate_trace_vietnam';emissions.mkdir(parents=True)
        (emissions/'aggregate.csv').write_text('country,aggregation,year,data_month,gas,sector,subsector,emissionsQuantity\nVNM,totals,2024,2024-02,co2,,,-3.5\n')
        (emissions/'sources.csv').write_text('source_id,country,year,gas,latitude,longitude,sector,subsector,source_type,annual_emissions_quantity\n123,VNM,2024,co2,10,105,power,electricity,point-source,7\n')
    sys.path[:0]=[str(output/'jobs/lakehouse/tests'),str(output/'jobs/lakehouse')]
    from provider_equivalence_integration import fixture
    for source in ('waqi','api_ninjas'):
        fixture(providers/('frozen-'+source),[{'hour':0},{'hour':0,'aqi':70,'parent':0},
                {'hour':1,'component':30.},{'hour':1,'component':40.},{'hour':2,'failed':True}],source)
    spark_image=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}','air-quality-spark:3.5.4-iceberg-1.7.1'],text=True).strip()
    task_image,_=task_image_alias(spark_image)
    cams=landing/'CAMS/EAC4';cams.mkdir(parents=True)
    message_count=48 if benchmark_days is None else (benchmark_days+2)*24
    program='''
from pathlib import Path
import eccodes as ec
import sys
files=sorted(Path('/source').glob('*/2003.grib'))
assert len(files)==20, 'Expected 20 real CAMS GRIB files'
for source in files:
    target=Path('/output')/source.parent.name/'2003.grib'
    target.parent.mkdir(exist_ok=True)
    with source.open('rb') as src, target.open('xb') as dst:
        for _ in range(int(sys.argv[1])):
            message=ec.codes_grib_new_from_file(src)
            assert message is not None, 'Source has fewer messages than the bounded fixture requires'
            try:dst.write(ec.codes_get_message(message))
            finally:ec.codes_release(message)
print('CAMS_ACCEPTANCE_FIXTURE_READY')
'''
    subprocess.run(['docker','run','--rm','--pull','never','--network','none',
        '--user',str(os.getuid())+':'+str(os.getgid()),
        '--mount','type=bind,src='+str(ROOT/'data/landing/CAMS/EAC4')+',dst=/source,readonly',
        '--mount','type=bind,src='+str(cams)+',dst=/output',
        '--entrypoint','python3',spark_image,'-c',program,str(message_count)],check=True,timeout=60)
    config=json.loads(subprocess.check_output(['docker','compose','config','--format','json'],cwd=ROOT))
    config['name']=project
    for key,network in config['networks'].items():network['name']=project+'-'+key
    paths={'airflow-spark-jobs':output/'jobs','airflow-spark-config':output/'config',
           'airflow-landing-data':landing,'airflow-supabase-sync':providers,'airflow-provider-staging':providers/'daily'}
    for key,volume in config['volumes'].items():
        volume['name']=project+'-'+key
        if key in paths:volume['driver_opts']['device']=str(paths[key])
    credentials=dict(MINIO_ROOT_USER='acceptance',MINIO_ROOT_PASSWORD=secrets.token_hex(24),
                     POSTGRES_USER='airflow',POSTGRES_PASSWORD=secrets.token_hex(24),POSTGRES_DB='airflow')
    for name,service in config['services'].items():
        service.pop('ports',None);service.pop('build',None);service['restart']='no'
        service['image']=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',service['image']],text=True).strip()
        env=service.setdefault('environment',{})
        if name=='nessie':
            # This catalog is local. Cloud resource detection can block startup
            # on an unreachable GCP metadata endpoint before the HTTP listener.
            env['OTEL_JAVA_DISABLED_RESOURCE_PROVIDERS']='io.opentelemetry.contrib.gcp.resource.GCPResourceProvider'
        for key in list(env):
            if key in credentials:env[key]=credentials[key]
            if key.startswith('SUPABASE_S3_') or key in ('AWS_CONNECTION_STRING','AWS_SECRET_KEY'):env[key]=''
        if 'AIRFLOW__DATABASE__SQL_ALCHEMY_CONN' in env:
            env['AIRFLOW__DATABASE__SQL_ALCHEMY_CONN']='postgresql+psycopg2://airflow:'+credentials['POSTGRES_PASSWORD']+'@postgres:5432/airflow'
        if name.startswith('airflow'):
            env.update(LAKEHOUSE_DOCKER_NETWORK=project+'-lakehouse-net',LAKEHOUSE_VOLUME_PREFIX=project+'-airflow',
                       LAKEHOUSE_WRITER_LOCK_VOLUME=project+'-airflow-writer-lock',
                       LAKEHOUSE_SPARK_IMAGE=task_image,AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION='true')
        if name=='airflow-init':env['AIRFLOW_ADMIN_PASSWORD']=secrets.token_hex(24)
        for mount in service.get('volumes',[]):
            if mount['type']!='bind':continue
            target=mount['target']
            if target=='/opt/airflow/dags':mount.update(source=str(output/'dags'),read_only=True)
            elif target in ('/opt/airflow/logs','/opt/airflow/plugins'):
                key='isolated-'+Path(target).name
                config['volumes'][key]={'name':project+'-'+key}
                mount.clear();mount.update(type='volume',source=key,target=target)
            elif target=='/opt/spark/work-dir/jobs':mount.update(source=str(output/'jobs'),read_only=True)
            elif target=='/opt/spark/work-dir/landing':mount.update(source=str(landing),read_only=True)
            elif target=='/opt/spark/work-dir/supabase-sync':mount.update(source=str(providers),read_only=True)
            elif target=='/opt/spark/conf':mount.update(source=str(output/'config'),read_only=True)
            elif target!='/var/run/docker.sock':mount['read_only']=True
    # No credentials enter the reviewable plan. Compose config is private.
    descriptor=os.open(output/'compose.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(descriptor,'w') as handle:json.dump(config,handle,indent=2)
    hashes={str(p.relative_to(output)):hashlib.sha256(p.read_bytes()).hexdigest()
            for folder in ('jobs','dags','config','landing','supabase-sync','backend') for p in sorted((output/folder).rglob('*'))
            if p.is_file() and '__pycache__' not in p.parts}
    plan=dict(version=2,project=project,compose=str(output/'compose.json'),source_hashes=hashes,
        compose_sha256=hashlib.sha256((output/'compose.json').read_bytes()).hexdigest(),
        fixture=('real static sources; synthetic providers (unused in Landing)' if real_static else 'synthetic CSV/reference/providers')+'; first '+str(message_count)+' real CAMS messages per field',
        benchmark_days=benchmark_days,
        landing_conf=dict(gold=dict(start_date='2003-01-01' if benchmark_days is None else '2003-01-02',
            end_date='2003-01-02' if benchmark_days is None else str(date(2003,1,2)+timedelta(days=benchmark_days)),
            chunk_days=1 if benchmark_days is None else 14)),
        daily_conf=dict(business_date='2024-02-29',reconcile_days=1,
            staged_root={source:'/opt/spark/work-dir/supabase-sync/frozen-'+source for source in ('waqi','api_ninjas')}))
    (output/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    print(json.dumps(dict(project=project,plan=str(output/'plan.json'),started=False,dag_triggered=False)))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--benchmark-days',type=int,choices=[7,14,28,31])
    parser.add_argument('--real-static',action='store_true',help='Copy actual static Landing sources read-only into the private fixture')
    args=parser.parse_args()
    prepare(args.output.resolve(),args.benchmark_days,args.real_static)


if __name__=='__main__':main()
