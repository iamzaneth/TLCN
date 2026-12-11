"""One local Lakehouse publication with exact physical snapshot pins and recovery.

Only explicitly owned canonical tables are writable. Source archives and
retained catalogs are never deletion targets.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
def spark_session(*args,**kwargs):
    from runtime import spark_session as create
    return create(*args,**kwargs)

def snapshot(*args,**kwargs):
    from runtime import snapshot as resolve
    return resolve(*args,**kwargs)

SILVER=('input_file','geography','location','series','cams_grid','cams_cube','observation','emission','spatial_weight','change_event')
GOLD=('aqi_hourly','aqi_daily','aqi_period','metric_period')
DIMENSIONS=('dim_location','dim_admin_unit','dim_boundary','dim_source','dim_series','dim_metric','dim_aqi_method','dim_date')
DOMAIN_FACTS=('fact_pollutant_measurement','fact_environmental_measurement','fact_pollutant_iaqi','fact_emission','fact_data_quality','fact_regulatory_exceedance')
GOLD=GOLD+DIMENSIONS+DOMAIN_FACTS
PHYSICAL={'aqi_hourly':'fact_aqi_hourly','aqi_daily':'fact_aqi_daily','aqi_period':'fact_aqi_period','metric_period':'stg_metric_period'}
KEYS={
 'input_file':['file_id'],'geography':['geography_id','component_id'],'location':['location_id'],
 'series':['series_id'],'cams_grid':['grid_id'],'cams_cube':['grid_id','valid_time_utc','metric'],
 'observation':['observation_id'],'emission':['record_id'],'spatial_weight':['cache_id','point_index'],
 'change_event':['event_id'],'aqi_hourly':['series_id','hour_start_utc'],
 'aqi_daily':['series_id','local_date'],'aqi_period':['series_id','period_grain','period_start'],
 'metric_period':['series_id','metric','granularity','period_start_utc']}
KEYS.update({name:[key] for name,key in [('dim_location','location_id'),('dim_admin_unit','admin_unit_id'),('dim_boundary','boundary_id'),('dim_source','source_id'),('dim_series','series_id'),('dim_metric','metric_id'),('dim_aqi_method','method_id'),('dim_date','local_date')]})
KEYS.update({n:['series_id','metric_id','granularity','period_start_utc'] for n in ('fact_pollutant_measurement','fact_environmental_measurement','fact_pollutant_iaqi')})
KEYS.update(fact_emission=['record_id'],fact_data_quality=['series_id','local_date'],fact_regulatory_exceedance=['series_id','metric_id','local_date','standard_version'])


def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'),default=str)
def identity(*parts):return hashlib.sha256(encoded(parts).encode()).hexdigest()
def checksum(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(4*1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def definition_files():
    paths=list(HERE.glob('*.py'))+[HERE/'schema.sql']+list((HERE/'aqi').glob('*.py'))
    # Legacy transforms are executable build inputs when used by the bridge.
    paths += list((HERE.parent/'silver').glob('*.py')) + [HERE.parent/'silver'/'legacy_silver.sql']
    return sorted(set(paths))


def archive_definition(spark,version,paths):
    from sources import bronze
    spark._lakehouse_input_files=[]
    ids=[bronze(spark,p,'platform/pipeline-definition',version,{'kind':'executable_definition','version':version,'relative_path':str(p.relative_to(HERE.parent))}) for p in paths]
    upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()))
    spark._lakehouse_input_files=None
    return sorted(set(ids))

def archive_input_inventory(spark,batch,scope,hashes,definition_version):
    import tempfile
    from sources import bronze
    payload=encoded(dict(scope=scope,source_hashes=hashes,definition_version=definition_version))
    with tempfile.TemporaryDirectory(prefix='aq-input-inventory-') as root:
        path=Path(root)/'input-inventory.json';path.write_text(payload)
        file_id=bronze(spark,path,'platform/input-inventory',batch,{'kind':'input_inventory','scope':scope})
        return dict(inventory_file_id=file_id,inventory_sha256=checksum(path))


def archived_source_hashes(spark,entry):
    """Read the frozen inventory of an older publication, with checksum proof."""
    if isinstance(entry.get('source_hashes'),dict):return entry['source_hashes']
    file_id=entry.get('inventory_file_id')
    if not file_id:raise ValueError('Published raw inventory missing; correction scope cannot be proven')
    found=spark.table(table('input_file')).where("file_id='"+file_id+"'").collect()
    if len(found)!=1:raise ValueError('Published raw inventory is not uniquely archived')
    record=found[0];path=spark._jvm.org.apache.hadoop.fs.Path(record.bronze_uri)
    fs=path.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
    from bronze import remote_sha256
    if remote_sha256(spark,fs,path)!=entry['inventory_sha256']:raise ValueError('Published raw inventory checksum mismatch')
    output=spark._jvm.java.io.ByteArrayOutputStream()
    spark._jvm.org.apache.hadoop.io.IOUtils.copyBytes(fs.open(path),output,65536,True)
    return json.loads(output.toString('UTF-8'))['source_hashes']

def validate_build_contract(contract,build_id):
    if not isinstance(contract,dict) or contract.get('build_id')!=build_id:raise ValueError('DAG build identity missing or mismatched')
    expected=contract.get('expected_scopes');completed=contract.get('completed_scopes')
    if not isinstance(expected,list) or not expected or not isinstance(completed,list):raise ValueError('Required build inventory missing')
    if set(expected)!=set(completed):raise ValueError('DAG build is incomplete or contains unplanned scopes')
    from legacy_snapshots import validate_manifest, WAQI_TABLES, EMISSION_TABLES, CAMS_TABLES, GEOGRAPHY_TABLES
    for name, tables in (('waqi', WAQI_TABLES), ('emissions', EMISSION_TABLES), ('cams', CAMS_TABLES), ('geography', GEOGRAPHY_TABLES)):
        if contract.get('silver_contract')=='legacy-v1' and any(s.startswith(name+'-silver:') for s in expected) and 'legacy_'+name+'_snapshots' not in contract:
            raise ValueError('Legacy Silver snapshot missing for '+name)
        if 'legacy_'+name+'_snapshots' in contract:
            validate_manifest(contract['legacy_'+name+'_snapshots'], tables)
    from legacy_snapshots import PROVIDER_TABLES
    provider_scopes={s for s in expected if s.startswith('providers:')}
    provider_pins=contract.get('legacy_provider_snapshots',{})
    if contract.get('silver_contract')=='legacy-v1' and set(provider_pins)!=provider_scopes:
        raise ValueError('Legacy provider snapshot scope inventory mismatch')
    for scope,entry in provider_pins.items():
        if scope not in provider_scopes or not all(entry.get(k) for k in ('dataset_id','run_id','batch_id','manifest')):
            raise ValueError('Invalid legacy provider scope pin')
        validate_manifest(entry['manifest'],PROVIDER_TABLES)
    return True


def bind_build_definition(contract, inputs, definition_version):
    """Reject a changed executable definition before resuming or activating.

    Older staged builds can adopt the explicit pin only when every completed
    scope already proves the same definition. Never rewrite a mismatched pin.
    """
    previous = contract.get('definition_version')
    if previous is not None and previous != definition_version:
        raise ValueError('Build definition changed; use a new build identity')
    for scope in contract['completed_scopes']:
        if inputs.get(scope, {}).get('definition_version') != definition_version:
            raise ValueError('Completed scope definition changed or missing: ' + scope)
    contract['definition_version'] = definition_version
    return contract


def table(name):
    if name in SILVER:return 'nessie.aq_silver.'+name
    if name in GOLD or name in ('publication','current'):return 'nessie.aq_gold.'+PHYSICAL.get(name,name)
    raise ValueError('Unknown AQ Lakehouse table '+name)
def rows(spark,name):return [r.asDict(recursive=True) for r in spark.table(table(name)).collect()]


def schema_contracts(spark):
    """Parse authoritative DDL with Spark, including nested types and nullability."""
    import re
    from pyspark.sql.types import StructType
    ddl=(HERE/'schema.sql').read_text()
    contracts={}
    for qualified, columns in re.findall(r'CREATE TABLE IF NOT EXISTS ([\w.]+)\s*\((.*?)\)\s*USING iceberg',ddl,re.S):
        parsed=spark._jsparkSession.sessionState().sqlParser().parseTableSchema(columns)
        contracts[qualified]=StructType.fromJson(json.loads(parsed.json()))
    expected={table(n) for n in SILVER+GOLD+('publication','current')}
    if set(contracts)!=expected:raise ValueError('DDL table inventory differs from canonical contract')
    return contracts


def bootstrap(spark):
    for statement in '\n'.join(l for l in (HERE/'schema.sql').read_text().splitlines() if not l.lstrip().startswith('--')).split(';'):
        if statement.strip():spark.sql(statement)
    contracts=schema_contracts(spark)
    for qualified, expected_schema in contracts.items():
        actual=spark.table(qualified).schema
        if actual != expected_schema:
            raise ValueError('Lakehouse schema mismatch: '+qualified+' expected='+expected_schema.json()+' actual='+actual.json()+'. No automatic destructive schema evolution is supported.')
    # Verify ownership before any mutation/recovery. Never accept a table whose
    # catalog location points to source archives or another application's prefix.
    for name in SILVER+GOLD+('publication','current'):
        details={r.col_name:r.data_type for r in spark.sql('DESCRIBE TABLE EXTENDED '+table(name)).collect()}
        expected='s3a://lakehouse/'+('silver/'+name if name in SILVER else 'gold/'+PHYSICAL.get(name,name))
        if details.get('Location','').rstrip('/')!=expected:raise ValueError('Lakehouse table ownership/location mismatch: '+name)
        if snapshot(spark,table(name)) is None:
            spark.createDataFrame([],spark.table(table(name)).schema).writeTo(table(name)).append()


def frame(spark,name,data):
    schema=spark.table(table(name)).schema
    if not data:return spark.createDataFrame([],schema)
    # A local Python list otherwise becomes one huge serialized Spark task
    # (170 MiB observed for one calendar month). Sample rows evenly, retain
    # every value/bit, and distribute the exact rows in bounded task batches.
    import math
    count=min(32,len(data))
    sample=[data[i*(len(data)-1)//max(1,count-1)] for i in range(count)]
    average=sum(len(encoded(row).encode()) for row in sample)/count
    partitions=max(1,min(512,math.ceil(average*len(data)/(512*1024))))
    return spark.createDataFrame(spark.sparkContext.parallelize(data,partitions),schema)
def upsert(spark,name,data):
    if not data:return
    from pyspark.sql import functions as F
    spark.catalog.refreshTable(table(name))
    df=frame(spark,name,data).persist();keys=KEYS[name]
    changed=None
    try:
        if df.groupBy(*keys).count().where('count>1').limit(1).count():raise ValueError('Duplicate Lakehouse batch key: '+name)
        if df.where(' OR '.join(k+' IS NULL' for k in keys)).limit(1).count():raise ValueError('NULL Lakehouse key: '+name)
        before=spark.table(table(name))
        for clock in ('valid_time_utc','hour_start_utc','local_date','period_start_utc','period_start'):
            if clock in keys:
                values=[r[clock] for r in data]
                before=before.where((F.col(clock)>=F.lit(min(values))) & (F.col(clock)<=F.lit(max(values))))
                break
        changed=df.exceptAll(before.select(*df.columns)).persist()
        if not changed.limit(1).count():return
        changed.createOrReplaceTempView('_lakehouse_upsert')
        match=' AND '.join('t.'+k+'=s.'+k for k in keys)
        spark.sql('MERGE INTO '+table(name)+' t USING _lakehouse_upsert s ON '+match+' WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *')
    finally:
        if changed is not None:changed.unpersist()
        df.unpersist()


def current(spark):
    found=rows(spark,'current')
    if len(found)>1:raise ValueError('Duplicate Lakehouse current publication')
    return found[0] if found else None

def validate_snapshot_pins(pins):
    """Reject partial/foreign manifests before any recovery or pointer write."""
    expected={table(name) for name in SILVER+GOLD}
    if not isinstance(pins,dict) or set(pins)!=expected:
        raise ValueError('Incomplete or foreign Lakehouse snapshot inventory')
    if any(type(value) is not int or value<=0 for value in pins.values()):
        raise ValueError('Invalid Lakehouse snapshot identity')
    return pins

def recover(spark,head=None):
    """Undo abandoned working heads; published readers always use pinned snapshots."""
    head=head or current(spark)
    if head:
        for qualified,pinned in validate_snapshot_pins(json.loads(head['snapshots_json'])).items():
            if snapshot(spark,qualified)!=pinned:
                spark.sql("CALL nessie.system.set_current_snapshot('"+qualified[len('nessie.') :]+"',"+str(pinned)+')')
    return head


def dashboard_bounds(spark, pins, previous=None):
    """Exact province-series availability for the immutable publication."""
    from pyspark.sql import functions as F

    def read(name):
        qualified = table(name)
        return spark.read.option('snapshot-id', str(pins[qualified])).table(qualified)

    names = ('dim_series', 'dim_source', 'dim_aqi_method', 'dim_location')
    dimensions = {name: pins[table(name)] for name in names}
    series = (read('dim_series').where(F.col('location_grain') == 'province')
              .join(read('dim_source').select('source_id', 'source_system'), 'source_id')
              .join(read('dim_aqi_method').select('method_id', 'method_version'), 'method_id'))
    locations = read('dim_location').select('location_id', 'province_id')
    products = [
        ('aqi_hourly', 'hour_start_utc', ['hourly']),
        ('aqi_daily', 'local_date', ['daily']),
        ('aqi_period', 'period_start', ['monthly', 'yearly']),
    ]
    result = {'dimensions': dimensions, 'series': {row.series_id: [row.source_system, row.method_version, row.applicability_profile, row.province_id]
                         for row in series.join(locations, 'location_id').select(
                             'series_id', 'source_system', 'method_version', 'applicability_profile', 'province_id').collect()}}
    for name, column, grains in products:
        # Reuse only when both fact and series snapshots match.
        signature = [pins[table(name)], *(dimensions[dimension] for dimension in names)]
        old = (previous or {}).get(name, {})
        if old.get('snapshots') == signature:
            result[name] = old
            continue
        data = read(name).join(F.broadcast(series.select('series_id')), 'series_id', 'left_semi')
        group = ['series_id'] + (['period_grain'] if len(grains) > 1 else [])
        fields = [F.min(column).alias('lo'), F.max(column).alias('hi')]
        if len(grains) > 1:
            fields.append(F.max('period_end').alias('period_end'))
        rows = {grain: {} for grain in grains}
        for entry in data.groupBy(*group).agg(*fields).collect():
            bounds = entry.asDict()
            grain = bounds.pop('period_grain', grains[0])
            for key in ('lo', 'hi'):
                if isinstance(bounds[key], datetime):
                    bounds[key] = bounds[key].replace(tzinfo=timezone.utc)
            rows[grain][bounds.pop('series_id')] = bounds
        result[name] = {'snapshots': signature, 'rows': rows}
    return result


def publication(spark,inputs,policies,validation,operation='build',fail_before_pointer=False,activate=True):
    head=current(spark)
    pins={table(n):snapshot(spark,table(n)) for n in SILVER+GOLD}
    validate_snapshot_pins(pins)
    parent=head['publication_id'] if head else None
    record=dict(publication_id=identity(pins,inputs,policies,operation,not fail_before_pointer,activate),parent_id=parent,operation=operation,
        snapshots_json=encoded(pins),inputs_json=encoded(inputs),policies_json=encoded(policies),
        validation_json=encoded(dict(validation,_activation_eligible=activate and not fail_before_pointer)),published_at=datetime.now(timezone.utc))
    found=spark.table(table('publication')).where("publication_id='"+record['publication_id']+"'").collect()
    if not found:
        if activate and not fail_before_pointer:
            previous = {}
            if parent:
                parent_record = spark.table(table('publication')).where(f"publication_id='{parent}'").first()
                if parent_record:
                    previous = json.loads(parent_record.validation_json).get('dashboard_bounds_v1', {})
            availability = [dict(scope=scope, **entry['source_availability']) for scope, entry in sorted(inputs.items())
                            if isinstance(entry, dict) and isinstance(entry.get('source_availability'), dict)]
            record['validation_json'] = encoded(dict(
                validation, _activation_eligible=True, dashboard_bounds_v1=dashboard_bounds(spark, pins, previous),
                source_availability_v1=availability,
            ))
        frame(spark,'publication',[record]).writeTo(table('publication')).append()
    else:record=found[0].asDict()
    if fail_before_pointer:raise RuntimeError('Injected before Lakehouse pointer activation')
    if not activate:return record
    if (current(spark) or {}).get('publication_id')!=parent:raise ValueError('Lakehouse publication parent changed')
    pointer=dict(channel='history',**{k:record[k] for k in ('publication_id','snapshots_json','published_at')})
    frame(spark,'current',[pointer]).createOrReplaceTempView('_lakehouse_current')
    spark.sql('MERGE INTO '+table('current')+' t USING _lakehouse_current s ON t.channel=s.channel WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *')
    return record


def staged(spark,build_id):
    if len(build_id)!=64 or any(c not in '0123456789abcdef' for c in build_id):raise ValueError('Invalid build identity')
    found=spark.table(table('publication')).where("operation='stage:"+build_id+"'").orderBy('published_at',ascending=False).limit(1).collect()
    if not found:return None
    record=found[0].asDict()
    if record['parent_id']!=(current(spark) or {}).get('publication_id'):raise ValueError('Publication changed during DAG build; replay required')
    return record


def restore(spark,publication_id):
    if len(publication_id)!=64 or any(c not in '0123456789abcdef' for c in publication_id):raise ValueError('Invalid publication identity')
    found=spark.table(table('publication')).where("publication_id='"+publication_id+"'").collect()
    if len(found)!=1:raise ValueError('Unknown Lakehouse publication')
    old=found[0].asDict()
    validation=json.loads(old['validation_json'])
    if not validation.get('_activation_eligible',True) or validation.get('failure_probe_only'):
        raise ValueError('Unactivated failed publication is not a rollback target')
    for qualified,pinned in validate_snapshot_pins(json.loads(old['snapshots_json'])).items():
        spark.read.option('snapshot-id',str(pinned)).table(qualified).limit(1).collect()
    pointer=dict(channel='history',**{k:old[k] for k in ('publication_id','snapshots_json','published_at')})
    frame(spark,'current',[pointer]).createOrReplaceTempView('_lakehouse_restore')
    spark.sql('MERGE INTO '+table('current')+' t USING _lakehouse_restore s ON t.channel=s.channel WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *')
    recover(spark)
    return old
