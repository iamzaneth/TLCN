"""Legacy provider Silver summaries plus immutable normalized revision evidence.

Gold consumes only pinned Silver evidence. Summary selection never determines
Gold correction precedence. Raw bytes remain in verified immutable Bronze.
"""
from datetime import date
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from copy import deepcopy

from core import identity, encoded, snapshot
from sources import instant
from legacy_ingest import SILVER_DIR, mirror, ensure_batch, MirrorMismatch
from legacy_snapshots import PROVIDER_TABLES, capture, read, validate_manifest

DATASETS = {'waqi': 'waqi/live', 'api_ninjas': 'api_ninjas/province_air_quality'}
EVIDENCE = 'nessie.silver.provider_revision'
SCOPES = 'nessie.silver.provider_scope'
PIPELINE = 'legacy-provider-revisions'
VERSION = '2.0.0'


def archive_scope_pins(inputs):
    """Keep a source's published pins when the next build replaces its contract."""
    old=inputs.get('__build_contract__',{}).get('legacy_provider_snapshots',{})
    for scope,pin in old.items():
        entry=inputs.get(scope)
        if not isinstance(entry,dict) or pin.get('batch_id')!=entry.get('batch_id'):
            raise ValueError('Published provider pin does not match its input scope')
        entry['legacy_provider_snapshot']=deepcopy(pin)


def reuse_scope_pin(contract,scope,entry):
    pin=entry.get('legacy_provider_snapshot')
    if not isinstance(pin,dict) or pin.get('batch_id')!=entry.get('batch_id'):
        raise ValueError('Unchanged provider scope has no verified Silver snapshot')
    validate_manifest(pin['manifest'],PROVIDER_TABLES)
    pins=contract.setdefault('legacy_provider_snapshots',{})
    if scope in pins and pins[scope]!=pin:raise ValueError('Provider snapshot changed within build')
    pins[scope]=deepcopy(pin)


def dependencies():
    if str(SILVER_DIR) not in sys.path:sys.path.insert(0, str(SILVER_DIR))
    import common
    import supabase_bronze_to_silver as job
    return common, job


def evidence_hash(payload, revisions):
    return identity('legacy-provider-evidence-v1', payload,
                    sorted(revisions, key=lambda row: row['revision_id']))


def migrate_summary_nullability(spark):
    """Explicit additive compatibility migration; preserve all existing rows.

    A missing overall reading or unverified province must remain NULL. The old
    Ninjas NOT NULL constraints cannot express the existing Gold contract.
    """
    fields = {
        'province_air_quality_location': ('admin_unit_version_id','admin_code'),
        'province_air_quality_hourly_observation': ('admin_unit_version_id','overall_aqi'),
        'province_air_quality_hourly_measurement': ('admin_unit_version_id',),
    }
    alterations=[]
    for name, columns in fields.items():
        qualified = 'nessie.silver.' + name
        schema = spark.table(qualified).schema
        for column in columns:
            expected = 'int' if column == 'overall_aqi' else 'string'
            if schema[column].dataType.simpleString() != expected:
                raise ValueError('Unsupported legacy provider schema: ' + qualified + '.' + column)
            if not schema[column].nullable:
                alterations.append('ALTER TABLE ' + qualified + ' ALTER COLUMN ' + column + ' DROP NOT NULL')
    for statement in alterations:spark.sql(statement)


def summary_records(prepared, source):
    """Translate typed normalized revisions to the restored transforms' input.

    No raw provider payload is stored here or read by the Gold adapter.
    """
    parts = {}
    for row in prepared['component_obs']:
        parts.setdefault((row['series_id'], row['source_file_id'], row['run_id'], row['time_start_utc']), {})[row['metric']] = row
    result = []
    for row in prepared['all_obs']:
        entry = dict(prepared['record_metadata'][row['revision_id']])
        location = prepared['locations'][prepared['descriptors'][row['series_id']]['location_id']]
        components = parts.get((row['series_id'], row['source_file_id'], row['run_id'], row['time_start_utc']), {})
        # Field rejection already produced typed NULLs during normalization.
        entry['validation_errors'] = {}
        if source == 'waqi':
            iaqi = {}
            for metric, part in components.items():
                native = metric[len('iaqi_'):] if metric.startswith('iaqi_') else metric[len('weather_'):]
                iaqi[native] = {'v': part['native_value']}
            raw = dict(status='ok', data=dict(idx=row['source_record'],
                time=dict(iso=instant(row['time_start_utc']).isoformat(), tz=entry.get('source_timezone')),
                aqi=row['value'], city=dict(name=location['name'], geo=[location['latitude'],location['longitude']]),
                iaqi=iaqi, dominentpol=entry.get('dominant_pollutant')))
        else:
            entry.update(location_id=location['location_id'], query_city=entry.get('query_city') or location['name'],
                         latitude=location['latitude'],longitude=location['longitude'])
            raw = {'overall_aqi': row['value']}
            for key, native in {'pm25':'PM2.5','pm10':'PM10','co':'CO','no2':'NO2','so2':'SO2','o3':'O3'}.items():
                raw[native] = dict(aqi=components['iaqi_'+key]['value'], concentration=components['concentration_'+key]['native_value'])
        entry['_manifest_source_file'] = entry['source_file'].rsplit('/',1)[0] + '/manifest.json'
        entry['_manifest_sha256'] = prepared['input_hashes'][row['run_id']]
        meta = SimpleNamespace(source_file=entry['source_file'], file_sha256=entry['source_file_sha256'])
        result.append((instant(row['scheduled_at_utc']),row['run_id'],entry,raw,meta))
    return result


def write_summaries(spark, common, job, prepared, source, run):
    records = summary_records(prepared, source)
    if not records:return
    if source == 'waqi':
        records, _ = job.latest_waqi_records(records)
        specs, _ = job.waqi(spark,records,run,allow_missing_overall=True,normalized_values=True)
    else:
        winners={}
        for record in records:
            key=(record[2]['location_id'],record[0])
            rank=(instant(record[2]['collected_at_utc']),record[1],record[4].source_file)
            if key not in winners or rank>winners[key][0]:winners[key]=(rank,record)
        records=[item[1] for item in winners.values()]
        resolved = {}
        # Use the same exact point/boundary result already normalized for Gold.
        # Do not invent an old admin version when the current reference lacks it.
        admins = {r.admin_code:r.admin_unit_version_id for r in spark.table('nessie.silver.admin_unit')
                  .where('is_current=true AND parent_code IS NULL').select('admin_code','admin_unit_version_id').collect()}
        for record in records:
            loc = prepared['locations'][record[2]['location_id']]
            code = loc['province_id']
            resolved[loc['location_id']] = (admins.get(code),code,loc['mapping_status'],1.0 if code else 0.0,0.0)
        specs, _ = job.ninjas(spark,records,run,resolved_locations=resolved,
                             allow_missing_overall=True,normalized_values=True)
    variables = job.variable_rows(source)
    common.merge_dataframe(spark,job.frame(spark,'variable',variables),'nessie.silver.variable',
                           ['source_system','source_variable','measurement_kind'])
    # Summaries are latest collected snapshots, with their complete metric bundle.
    # Preserve newer existing summaries during an older-window reconciliation.
    headers = specs[-2][1]
    header_table, _, header_keys, _, _ = specs[-2]
    prior = {tuple(r[k] for k in header_keys):r for r in spark.table('nessie.silver.'+header_table).collect()}
    retained_ids = set()
    for row in headers:
        old = prior.get(tuple(row[k] for k in header_keys))
        if old is None or instant(row['collected_at_utc']) >= instant(old.collected_at_utc):
            retained_ids.add(row['observation_id'])
    for name, values, keys, compare, update in specs:
        if name.endswith(('_hourly_observation','_hourly_measurement')):
            values = [row for row in values if row['observation_id'] in retained_ids]
        values, _ = job.distinct(values,keys,compare,name)
        if name in ('waqi_station','waqi_station_source','waqi_station_variable'):
            job.merge_checked(spark,name,values,keys,compare,run,update=update)
        elif values:
            common.merge_dataframe(spark,job.frame(spark,name,values),'nessie.silver.'+name,keys,update=True)


def ingest_silver(spark, root, batch_id, start, end, policies, source):
    """Bronze verification -> old Silver summaries + every normalized revision."""
    if source not in DATASETS:raise ValueError('Legacy provider requires one explicit source')
    pending = getattr(spark,'_lakehouse_input_files',None)
    if pending is None:raise ValueError('Coordinated provider Bronze inventory required')
    offset=len(pending)
    from provider import prepare
    from sources import bronze
    prepared = prepare(spark,root,batch_id,start,end,policies,source)
    common, job = dependencies()
    common.bootstrap_schema(spark,str(SILVER_DIR/'legacy_silver.sql'))
    from legacy_schema_audit import require_tables
    require_tables(spark,(EVIDENCE,SCOPES))
    migrate_summary_nullability(spark)
    dataset = DATASETS[source]
    base = Path(root)/'provider-manifests'
    # Archive the reporting inventory as well as every manifest/raw object.
    bronze(spark,base/'inventory.json',dataset,batch_id,{'kind':'provider_reporting_scope'})
    files = {}
    for row in pending[offset:]:
        if row['dataset_id'] != dataset:continue
        path = Path(row['source_path'])
        relative = path.relative_to(base/source).as_posix() if path != base/'inventory.json' else '_reporting_inventory.json'
        files[relative] = dict(relative_file=relative,uri=row['bronze_uri'],sha256=row['sha256'],bytes=row['bytes'])
    files = list(files.values())
    mirror_base, metadata = mirror(spark,dataset,batch_id,files)
    try:batch = ensure_batch(spark,common,mirror_base,dataset,batch_id,files,metadata)
    except MirrorMismatch:
        mirror_base, metadata = mirror(spark,dataset,batch_id,files,force_fresh=True)
        batch = ensure_batch(spark,common,mirror_base,dataset,batch_id,files,metadata)
    dataset_id = common.register_dataset(spark,batch,description='Legacy provider Silver with complete revision evidence')
    run = common.start_run(spark,batch,dataset_id,PIPELINE,pipeline_version=VERSION)
    try:
        if not run.skipped:
            revisions = []
            if 'availability' not in prepared:
                revisions = prepared.pop('all_obs') + prepared.pop('component_obs')
            # Canonical lineage and IDs bind the source revision, not a summary
            # winner or an ingestion attempt. The evidence digest is lossless.
            payload = encoded(prepared)
            digest = evidence_hash(json.loads(payload),json.loads(encoded(revisions)))
            if revisions:
                values=[dict(row,ingestion_run_id=run.run_id,bronze_batch_id=batch_id,dataset_id=dataset_id) for row in revisions]
                common.merge_dataframe(spark,job.frame(spark,'provider_revision',values),EVIDENCE,
                                       ['ingestion_run_id','revision_id'])
            elif snapshot(spark,EVIDENCE) is None:
                spark.createDataFrame([],spark.table(EVIDENCE).schema).writeTo(EVIDENCE).append()
            scope = dict(ingestion_run_id=run.run_id,bronze_batch_id=batch_id,dataset_id=dataset_id,source_system=source,
                         scope_start=start,scope_end=end,payload_json=payload,revision_count=len(revisions),evidence_sha256=digest)
            common.merge_dataframe(spark,job.frame(spark,'provider_scope',[scope]),SCOPES,['ingestion_run_id'])
            if revisions:
                prepared['all_obs']=[row for row in revisions if row['metric']=='aqi']
                prepared['component_obs']=[row for row in revisions if row['metric']!='aqi']
                write_summaries(spark,common,job,prepared,source,run)
            common.finish_run(spark,run,status='succeeded',input_rows=len(revisions),output_rows=len(revisions))
    except Exception as exc:
        if not run.skipped:common.finish_run(spark,run,status='failed',error_message=str(exc))
        raise
    manifest = capture(spark,PROVIDER_TABLES)
    return dict(dataset_id=dataset_id,run_id=run.run_id,batch_id=batch_id,manifest=manifest)


def prepare_pinned(spark, manifest, dataset_id, run_id, batch_id, start, end, source):
    """Reconstruct only normalized, successful, batch-matched Silver evidence."""
    from pyspark.sql import functions as F
    validate_manifest(manifest,PROVIDER_TABLES)
    runs = read(spark,manifest,'nessie.silver.ingestion_run',PROVIDER_TABLES).where(F.col('run_id')==run_id).collect()
    if len(runs)!=1 or runs[0].status!='succeeded' or runs[0].dataset_id!=dataset_id or runs[0].bronze_batch_id!=batch_id:
        raise ValueError('Legacy provider ingestion run is not successful or batch matched')
    scopes = read(spark,manifest,SCOPES,PROVIDER_TABLES).where(F.col('ingestion_run_id')==run_id).collect()
    if len(scopes)!=1:raise ValueError('Legacy provider scope is missing or duplicated')
    scope=scopes[0]
    if (scope.dataset_id!=dataset_id or scope.bronze_batch_id!=batch_id or scope.source_system!=source
            or scope.scope_start!=start or scope.scope_end!=end):raise ValueError('Legacy provider scope mismatch')
    values = read(spark,manifest,EVIDENCE,PROVIDER_TABLES).where(F.col('ingestion_run_id')==run_id).limit(1500001).collect()
    if len(values)>1500000:raise ValueError('Legacy provider revision scope exceeds bounded budget')
    revisions=[]
    for value in values:
        row=value.asDict(recursive=True)
        if row.pop('dataset_id')!=dataset_id or row.pop('bronze_batch_id')!=batch_id:
            raise ValueError('Legacy provider revision dataset/batch mismatch')
        row.pop('ingestion_run_id')
        # Non-overall observations do not carry a supersession edge in the
        # canonical schema. Strip the nullable storage-only field on replay.
        if row['metric']!='aqi':row.pop('supersedes_revision_id')
        for name in ('time_start_utc','observed_at_utc','scheduled_at_utc','collected_at_utc'):
            if row[name] is not None:row[name]=instant(row[name])
        revisions.append(row)
    payload=json.loads(scope.payload_json)
    if (scope.revision_count!=len(revisions) or len({r['revision_id'] for r in revisions})!=len(revisions)
            or evidence_hash(payload,json.loads(encoded(revisions)))!=scope.evidence_sha256):
        raise ValueError('Legacy provider revision evidence changed or incomplete')
    if 'availability' in payload:return payload
    for descriptor in payload['descriptors'].values():
        for name in ('active_from','active_until'):
            if descriptor.get(name):descriptor[name]=date.fromisoformat(descriptor[name])
    payload['request_slots']=[(key,instant(clock)) for key,clock in payload['request_slots']]
    payload['all_obs']=[row for row in revisions if row['metric']=='aqi']
    payload['component_obs']=[row for row in revisions if row['metric']!='aqi']
    return payload


def ingest(spark, root, batch, start, end, policies, source, contract, scope):
    result=ingest_silver(spark,root,batch,start,end,policies,source)
    pins=contract.setdefault('legacy_provider_snapshots',{})
    entry=dict(result)
    if scope in pins:
        previous=pins[scope]
        if any(previous.get(key)!=entry[key] for key in ('dataset_id','run_id','batch_id')):
            raise ValueError('Legacy provider snapshots changed during build')
        # Another completed source may have moved shared table heads. A retry
        # reuses its own original pins, never recaptures those newer heads.
        entry=previous
    pins[scope]=entry
    prepared=prepare_pinned(spark,entry['manifest'],entry['dataset_id'],entry['run_id'],batch,start,end,source)
    if 'availability' in prepared:return prepared
    from provider import materialize
    return materialize(spark,prepared,batch,start,end,policies)
