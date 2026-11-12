"""Test old administrative Silver and Gold staging with isolated Iceberg."""
import hashlib, json, re, tempfile
from pathlib import Path
from pyspark.sql import SparkSession
import legacy_ingest
from legacy_local_fixture import batch as local_batch
legacy_ingest.ensure_batch = local_batch
from legacy_snapshots import GEOGRAPHY_TABLES, capture
from legacy_geography import materialize_pinned

with tempfile.TemporaryDirectory(prefix='legacy-geography-e2e-') as tmp:
    root=Path(tmp); base=root/'files'; files=[]; metadata=[]; records=[]
    dataset='reference/vietnamese-provinces-database'
    def add(relative, contents):
        path=base/relative; path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(contents),encoding='utf8'); sha=hashlib.sha256(path.read_bytes()).hexdigest()
        files.append(dict(relative_file=relative,uri='s3a://lakehouse/bronze/test',sha256=sha,bytes=path.stat().st_size))
        metadata.append((relative,path.suffix[1:],path.stat().st_size,sha,path.as_uri()))
        records.append(dict(relative_path=dataset+'/'+relative,record=dict(dataset_id=dataset,sha256=sha,file_id='file-'+relative)))
    def unit(code,kind,parent=None):
        item=dict(Code=code,Name='Name '+code,NameEn='Name '+code,FullName='Full '+code,FullNameEn='Full '+code,
                  CodeName='code_'+code,AdministrativeUnitShortName=kind,PostalCodePrefix='10000',PostalCode='10000')
        if parent is not None:item['ProvinceCode']=parent
        return item
    def shape(code):
        return dict(type='FeatureCollection',features=[dict(type='Feature',properties={'code':code},geometry=dict(type='Polygon',coordinates=[[[105,10],[106,10],[106,11],[105,10]]]))])
    provinces=[]
    for i in range(34):
        code=str(i).zfill(2); province=unit(code,'province'); province['Wards']=[]
        if i<2:
            ward='w'+code; province['Wards']=[unit(ward,'ward',code)]
            island=('hoang_sa','truong_sa')[i]
            add('json/geojson/'+code+'_province/wards/'+ward+'_'+island+'.geojson',shape(ward))
        provinces.append(province)
        add('json/geojson/'+code+'_province/'+code+'_province.geojson',shape(code))
    source_metadata=dict(GeneratedAt='2025-01-01T00:00:00Z',DatasetVersion='v1')
    add('json/vn_provinces_metadata.json',source_metadata)
    add('json/full_json_generated_data_vn_units.json',provinces)
    open_dataset='reference/vietnam_administrative_divisions'
    open_base=root/'open'/'files'; open_files=[]; open_metadata=[]; open_records=[]
    def add_open(relative, contents):
        path=open_base/relative; path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(contents),encoding='utf8'); sha=hashlib.sha256(path.read_bytes()).hexdigest()
        open_files.append(dict(relative_file=relative,uri='s3a://lakehouse/bronze/test',sha256=sha,bytes=path.stat().st_size))
        open_metadata.append((relative,path.suffix[1:],path.stat().st_size,sha,path.as_uri()))
        open_records.append(dict(relative_path=open_dataset+'/'+relative,record=dict(dataset_id=open_dataset,sha256=sha,file_id='open-'+relative,bronze_uri='s3a://lakehouse/bronze/test',bytes=path.stat().st_size)))
    def open_unit(code,level,parent):
        return dict(id=code,code={'id':code},level=level,level_name={'local':'unit'},
                    name={'local':'Name '+code,'en':'Name '+code,'slug':'s'+code},zip_codes=['10000'],parent=parent)
    add_open('metadata/source.json',dict(snapshot_date='2024-01-01',git_commit='...',source_url='https://example.invalid'))
    add_open('all-province.json',[open_unit('00',1,None)])
    add_open('all-ward.json',[open_unit('w00',2,{'id':'00'})])
    spark=(SparkSession.builder.master('local[1]').appName('legacy-geography-e2e')
        .config('spark.sql.catalog.nessie','org.apache.iceberg.spark.SparkCatalog')
        .config('spark.sql.catalog.nessie.type','hadoop').config('spark.sql.catalog.nessie.warehouse',str(root/'warehouse'))
        .config('spark.sql.shuffle.partitions','2').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    try:
        spark.conf.unset('spark.sql.catalog.nessie.catalog-impl'); spark.conf.unset('spark.sql.catalog.nessie.io-impl')
        legacy_ingest.mirror=lambda spark,dataset,batch,files: ((open_base.as_uri(),open_metadata) if dataset==open_dataset else (base.as_uri(),metadata))
        result=legacy_ingest.ingest(spark,dataset,'c'*64,files)
        manifest=capture(spark,GEOGRAPHY_TABLES)
        ddl=re.sub(r"LOCATION\s+'s3a://[^']+'",'',Path('/opt/spark/work-dir/jobs/lakehouse/schema.sql').read_text())
        for statement in ddl.split(';'):
            if 'CREATE NAMESPACE' in statement or any('nessie.aq_silver.'+name+' (' in statement for name in ('geography','location')):
                spark.sql(statement)
        counts=materialize_pinned(spark,manifest,result['dataset_id'],source_metadata,records)
        assert counts['provinces']==34 and counts['components']==36
        from legacy_workflow import static_silver
        for item in records:
            item['record'].update(bronze_uri='s3a://lakehouse/bronze/test',bytes=1)
        contract={'build_id':'test'}
        static_silver(spark,'reference_admin',contract,'c'*64,open_records)
        counts=static_silver(spark,'geography',contract,'c'*64,records,source_metadata)
        assert counts['provinces']==34 and counts['components']==36
        original=contract['legacy_geography_snapshots']
        # An unrelated source advances the shared ingestion_run table. Replaying
        # this same source/build must reuse its own earlier snapshot manifest.
        static_silver(spark,'reference_admin',contract,'d'*64,open_records)
        replay=static_silver(spark,'geography',contract,'c'*64,records,source_metadata)
        assert replay['provinces']==34 and contract['legacy_geography_snapshots']==original
        print('LEGACY_GEOGRAPHY_END_TO_END_PASSED',flush=True)
    finally:
        spark.stop()
