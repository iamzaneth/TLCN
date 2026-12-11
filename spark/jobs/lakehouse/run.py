"""AQ Lakehouse rebuild from original sources; only declared source inputs.

Usage: spark-submit .../lakehouse/run.py --sources geography,waqi,emissions
       spark-submit .../lakehouse/run.py --sources cams --start 2003-01-02 --end 2003-01-03
"""
import argparse
from contextlib import contextmanager
from datetime import date,datetime,timezone,timedelta
import fcntl
import json
from pathlib import Path
import resource
import time
from core import HERE,SILVER,GOLD,KEYS,identity,checksum,encoded,table,bootstrap,recover,current,publication,spark_session

DATASET={'geography':'reference/vietnamese-provinces-database','reference_admin':'reference/vietnam_administrative_divisions','waqi':'waqi/historical','emissions':'climate_trace/climate_trace_vietnam','cams':'CAMS/EAC4','providers':'provider-manifests'}


def source_paths(root,kind,provider_source='all',legacy_silver=False,start=None,end=None):
    base=root/DATASET[kind]
    if kind=='cams':
        from cams import annual_sources
        return sorted(path for group in annual_sources(root,start,end).values() for path in group.values())
    if kind=='providers':
        inventory=base/'inventory.json'
        if not inventory.is_file():return []
        content=json.loads(inventory.read_text());selected={inventory}
        def bounded(relative):
            path=(base/relative).resolve()
            if base.resolve() not in path.parents:raise ValueError('Provider inventory path outside staged source root')
            return path
        for run in content.get('runs',[]):
            if provider_source!='all' and run['source']!=provider_source:continue
            manifest=bounded(run['manifest_relative_path']);selected.add(manifest)
            for record in json.loads(manifest.read_text())['records']:
                if record.get('raw_object_path') and (run['source']!='waqi' or record.get('raw_stored') is True):selected.add(bounded(record['raw_object_path']))
        return sorted(selected)
    if kind=='geography':
        if legacy_silver:
            return sorted(p for p in base.rglob('*') if p.is_file())
        return sorted(list((base/'json').glob('*.json'))+list((base/'json/geojson').glob('*/*.geojson'))+
            [p for p in (base/'json/geojson').glob('*/*/*.geojson') if 'hoang_sa' in p.name or 'truong_sa' in p.name])
    if kind=='reference_admin' and legacy_silver:return sorted(p for p in base.rglob('*') if p.is_file())
    return sorted(p for p in base.rglob('*') if p.is_file() and p.suffix.lower() in ('.csv','.grib','.json'))


def validate(spark):
    counts={}
    for name in SILVER+GOLD:
        frame=spark.table(table(name));counts[name]=frame.count()
        keys=KEYS[name]
        if frame.groupBy(*keys).count().where('count>1').limit(1).count():raise ValueError('Duplicate logical key '+name)
        if frame.where(' OR '.join(k+' IS NULL' for k in keys)).limit(1).count():raise ValueError('NULL logical key '+name)
    if spark.table(table('aqi_daily')).where('value IS NOT NULL AND (NOT is_eligible OR value<0 OR isnan(value))').limit(1).count():raise ValueError('Invalid daily AQI')
    if spark.table(table('aqi_daily')).where("value_kind='provider_daily_hourly_mean' AND value IS NOT NULL AND abs(value-sum_hourly_aqi/valid_hours)>1e-10").limit(1).count():raise ValueError('Provider arithmetic mismatch')
    for name in ('fact_pollutant_measurement','fact_environmental_measurement'):
        if spark.table(table(name)).where("unit_verification_status='unverified' AND (value IS NOT NULL OR sum_value IS NOT NULL OR minimum IS NOT NULL OR maximum IS NOT NULL OR valid_samples<>0)").limit(1).count():
            raise ValueError('Unverified native units populated standardized Gold fields: '+name)
    return counts


@contextmanager
def metric_layout_phase(phase, qualified=None):
    start = time.monotonic()
    try:
        yield
    except BaseException:
        completed = False
        raise
    else:
        completed = True
    finally:
        print('AQ_METRIC_LAYOUT_PHASE ' + encoded(dict(
            phase=phase, table=qualified, completed=completed, elapsed_seconds=round(time.monotonic()-start, 3),
        )), flush=True)


def rewrite_metric_layout(spark, qualified, original):
    """Evolve and verify one metric mart while its publication remains pinned."""
    from core import snapshot

    catalog, namespace, name = qualified.split('.')
    iceberg = spark._jvm.org.apache.iceberg.spark.Spark3Util.loadIcebergTable(spark._jsparkSession, qualified)
    if not any(field.name() == 'granularity' for field in iceberg.spec().fields()):
        with metric_layout_phase('partition_evolution', qualified):
            spark.sql(f'ALTER TABLE {qualified} ADD PARTITION FIELD granularity').collect()
            iceberg.refresh()
    spec_id = iceberg.spec().specId()
    old_data_files = f'content = 0 AND spec_id <> {spec_id}'
    if not spark.table(qualified + '.files').where(old_data_files).limit(1).count():
        return original
    with metric_layout_phase('rewrite_files', qualified):
        spark.sql(f"""CALL {catalog}.system.rewrite_data_files(
            table => '{namespace}.{name}',
            options => map('rewrite-all', 'true', 'target-file-size-bytes', '134217728')
        )""").collect()
    with metric_layout_phase('rewrite_manifests', qualified):
        spark.sql(f"CALL {catalog}.system.rewrite_manifests(table => '{namespace}.{name}')").collect()
    with metric_layout_phase('exact_equivalence', qualified):
        candidate = snapshot(spark, qualified)
        if spark.table(qualified + '.files').where(old_data_files).limit(1).count():
            raise ValueError('Metric partition rewrite left files on the previous spec')
        old = spark.read.option('snapshot-id', str(original)).table(qualified)
        new = spark.read.option('snapshot-id', str(candidate)).table(qualified)
        if old.exceptAll(new).limit(1).count() or new.exceptAll(old).limit(1).count():
            raise ValueError('Metric partition rewrite changed published observations')
    return candidate


def optimize_metric_layout(spark, head):
    """Publish an exact physical rewrite under the normal exclusive writer lease."""
    pins = json.loads(head['snapshots_json'])
    rewritten = {}
    for name in ('fact_pollutant_measurement', 'fact_environmental_measurement', 'fact_pollutant_iaqi'):
        qualified = table(name)
        original = pins[qualified]
        rewritten[name] = {'before': original, 'after': rewrite_metric_layout(spark, qualified, original)}
    validation = json.loads(head['validation_json'])
    if all(item['before'] == item['after'] for item in rewritten.values()) and (
        'dashboard_bounds_v1' in validation and 'source_availability_v1' in validation
    ):
        return head
    validation['metric_layout_equivalence'] = rewritten
    with metric_layout_phase('publish_metadata_and_activate'):
        return publication(spark, json.loads(head['inputs_json']), json.loads(head['policies_json']), validation,
                           operation='maintenance:metric-granularity-partition')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sources',default='geography,waqi,emissions')
    p.add_argument('--landing',default='/opt/spark/work-dir/landing')
    p.add_argument('--provider-root',default='/opt/spark/work-dir/supabase-sync')
    p.add_argument('--provider-source',choices=('all','waqi','api_ninjas'),default='all')
    p.add_argument('--start',type=date.fromisoformat);p.add_argument('--end',type=date.fromisoformat)
    p.add_argument('--policies',default=str(HERE/'policies.json'))
    p.add_argument('--mode',choices=('full','incremental'),default='incremental')
    p.add_argument('--fail-before-pointer',action='store_true')
    p.add_argument('--restore');p.add_argument('--force',action='store_true')
    p.add_argument('--rebuild-dependencies',action='store_true',help='Require complete bounded retained dependency scope before geography/policy changes')
    p.add_argument('--build-id',help='Stage artifacts for one coordinated DAG run')
    p.add_argument('--activate-build',help='Validate and activate an entire staged DAG run')
    p.add_argument('--required-scopes',help='JSON scope inventory for coordinated activation')
    p.add_argument('--static-phase',choices=('combined','bronze','silver','gold'),default='combined')
    p.add_argument('--legacy-silver',action='store_true',help='Build from the restored Silver contracts in a coordinated build')
    p.add_argument('--cams-phase',choices=('combined','bronze','silver','gold'),default='combined')
    p.add_argument('--validate-only',action='store_true',help='Validate a complete staged build without activation')
    p.add_argument('--verify-current',action='store_true',help='Validate the active dimensional publication')
    p.add_argument('--optimize-metric-layout', action='store_true', help='Rewrite the three verified serving facts by calendar month and grain')
    p.add_argument('--expected-publication', help='Abort metric maintenance if the active publication changed since preflight')
    args=p.parse_args();kinds=args.sources.split(',')
    if args.optimize_metric_layout and (args.build_id or args.activate_build or args.restore or args.verify_current or args.validate_only):
        p.error('Metric maintenance requires its own writer lease')
    if args.expected_publication and not args.optimize_metric_layout:
        p.error('--expected-publication requires --optimize-metric-layout')
    if args.legacy_silver and 'providers' in kinds and args.provider_source=='all':
        raise ValueError('Legacy provider requires one explicit source')
    if args.legacy_silver and not args.build_id:
        raise ValueError('Legacy Silver requires a coordinated build')
    if args.legacy_silver and (('cams' in kinds and args.cams_phase=='combined') or
            (any(k in ('geography','reference_admin','waqi','emissions') for k in kinds) and args.static_phase=='combined')):
        raise ValueError('Legacy Silver requires explicit Bronze, Silver or Gold phase')
    if any(k not in DATASET for k in kinds):raise ValueError('Unknown source adapter')
    if 'geography' in kinds and 'cams' in kinds and kinds.index('geography')>kinds.index('cams'):
        raise ValueError('Geography must precede dependent CAMS processing')
    if any(k in ('cams','providers') for k in kinds) and (not args.start or not args.end or (args.end-args.start).days<=0 or ((args.end-args.start).days>31 and args.cams_phase not in ('bronze','silver'))):
        raise ValueError('CAMS/provider processing requires bounded 1..31 local days')
    if args.cams_phase != 'combined' and (kinds != ['cams'] or not args.build_id):
        raise ValueError('Separated CAMS phases require a coordinated CAMS-only build')
    if 'reference_admin' in kinds and (not args.legacy_silver or args.static_phase not in ('bronze','silver')):
        raise ValueError('Additional administrative input requires a legacy Bronze or Silver phase')
    if args.static_phase!='combined' and (not args.build_id or any(k not in ('geography','reference_admin','waqi','emissions') for k in kinds) or (args.static_phase in ('bronze','silver') and len(kinds)!=1)):
        raise ValueError('Separated static phases require coordinated static-only build scopes')
    policies=json.loads(Path(args.policies).read_text())
    # Validate explicit candidate policy, no hidden thresholds.
    from analytics import periods
    d=policies['daily'];r=policies['period']
    if d['expected_hours']!=24 or type(d['minimum_valid_hours']) is not int or not 1<=d['minimum_valid_hours']<=24:raise ValueError('Invalid explicit daily policy')
    if r['denominator']!='calendar' or not 0<=r['minimum_coverage']<=1 or r['minimum_valid_days']<1:raise ValueError('Invalid period policy')
    begin=time.monotonic();root=Path(args.landing).resolve()
    with open('/tmp/tlcn-gold-writer.lock','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        spark=spark_session()
        try:
            from core import staged
            spark.sparkContext.setLogLevel('WARN')
            if args.expected_publication and (current(spark) or {}).get('publication_id') != args.expected_publication:
                raise ValueError('Active publication changed since migration preflight')
            bootstrap(spark)
            if args.activate_build:
                if len(args.activate_build)!=64 or any(c not in '0123456789abcdef' for c in args.activate_build):raise ValueError('Invalid build identity')
                completed=spark.table(table('publication')).where("operation='activate:"+args.activate_build+"'").limit(1).collect()
                if completed and (current(spark) or {}).get('publication_id')==completed[0].publication_id:
                    print('AQ_DAG_ALREADY_ACTIVATED '+completed[0].publication_id,flush=True);return
            from core import definition_files,archive_definition,archive_input_inventory,bind_build_definition
            definitions=definition_files();definition_hashes={str(f.relative_to(HERE.parent)):checksum(f) for f in definitions}
            code=identity(definition_hashes)
            candidate=staged(spark,args.activate_build or args.build_id) if args.activate_build or args.build_id else None
            if candidate:
                candidate_inputs=json.loads(candidate['inputs_json'])
                candidate_contract=candidate_inputs.get('__build_contract__')
                if not isinstance(candidate_contract,dict):raise ValueError('Staged build contract missing')
                bind_build_definition(candidate_contract,candidate_inputs,code)
            head=recover(spark,candidate)
            if args.optimize_metric_layout:
                if head is None:
                    raise ValueError('No active dimensional publication')
                # recover() returns the pointer. Retain the scientific contract
                # and validation attached to the registered publication.
                old = spark.table(table('publication')).where(f"publication_id='{head['publication_id']}'").first()
                record = optimize_metric_layout(spark, old.asDict())
                print('AQ_METRIC_LAYOUT_PUBLISHED ' + record['publication_id'], flush=True)
                return
            if args.verify_current:
                if head is None:raise ValueError('No active dimensional publication')
                from dimensional import validate_relationships
                validate_relationships(spark)
                print('AQ_CURRENT_VERIFIED '+encoded({'publication_id':head['publication_id'],'counts':validate(spark)}),flush=True);return
            if args.activate_build:
                if candidate is None:raise ValueError('No completed staged artifacts for this DAG build')
                contract=json.loads(candidate['inputs_json']).get('__build_contract__')
                from core import validate_build_contract
                validate_build_contract(contract,args.activate_build)
                from legacy_snapshots import verify_build_snapshots
                verify_build_snapshots(spark,contract)
                from dimensional import validate_relationships
                validate_relationships(spark)
                counts=validate(spark)
                if args.validate_only:
                    print('AQ_DAG_VALIDATED_ONLY '+candidate['publication_id'],flush=True);return
                record=publication(spark,json.loads(candidate['inputs_json']),json.loads(candidate['policies_json']),counts,operation='activate:'+args.activate_build,fail_before_pointer=args.fail_before_pointer)
                print('AQ_DAG_ACTIVATED '+record['publication_id'],flush=True);return
            if args.restore:
                from core import restore
                record=restore(spark,args.restore);print('AQ_RESTORED '+record['publication_id'],flush=True);return
            previous=[]
            if head:
                previous=spark.table(table('publication')).where("publication_id='"+head['publication_id']+"'").collect()
            inputs=json.loads(previous[0].inputs_json) if previous else {}
            from dependencies import policy_plan,scientific_definition_guard
            archived=[]
            if inputs and '__scientific_contract__' not in inputs:
                from pyspark.sql import functions as F
                definitions={entry['definition_version'] for entry in inputs.values() if isinstance(entry,dict) and entry.get('definition_version')}
                file_ids={f for version in definitions for f in inputs.get('__definition_versions__',{}).get(version,[])}
                archived=[r.asDict(recursive=True) for r in spark.table(table('input_file')).where(F.col('file_id').isin(sorted(file_ids))).limit(10001).collect()]
                if len(archived)>10000:raise ValueError('Scientific provenance migration exceeds bounded definition inventory')
            scientific=scientific_definition_guard(inputs,archived)
            inputs['__scientific_contract__']=scientific
            old_policies=json.loads(previous[0].policies_json) if previous else {}
            dependency_policy=policy_plan(old_policies,policies,inputs,kinds,args.start,args.end,args.rebuild_dependencies)
            spark._lakehouse_dependency_context=dict(inputs=inputs,start=args.start,end=args.end,sources=kinds,enabled=args.rebuild_dependencies)
            contract=None
            if args.build_id:
                expected=json.loads(args.required_scopes or '[]')
                if not isinstance(expected,list) or not expected or any(not isinstance(s,str) for s in expected):raise ValueError('Explicit required DAG scope inventory missing')
                contract=inputs.get('__build_contract__')
                if not candidate:
                    from legacy_provider import archive_scope_pins
                    archive_scope_pins(inputs)
                    contract=dict(build_id=args.build_id,expected_scopes=sorted(set(expected)),completed_scopes=[])
                if contract['build_id']!=args.build_id or contract['expected_scopes']!=sorted(set(expected)):raise ValueError('Conflicting DAG build contract')
                silver_contract='legacy-v1' if args.legacy_silver else 'current-v1'
                if candidate and 'silver_contract' not in contract and args.legacy_silver:
                    raise ValueError('Cannot resume an older build with legacy Silver')
                if contract.setdefault('silver_contract',silver_contract)!=silver_contract:
                    raise ValueError('Silver contract changed during build')
                inputs['__build_contract__']=contract
            timings={};results={};changed=False;work=[]
            definition_archived=False
            if contract:
                bind_build_definition(contract,inputs,code)
            for kind in kinds:
                t=time.monotonic();source_root=Path(args.provider_root).resolve() if kind=='providers' else root
                frozen_cams=args.legacy_silver and kind=='cams' and args.cams_phase=='gold'
                if frozen_cams:
                    scopes=[s for s in contract['expected_scopes'] if s.startswith('cams-silver:')] if contract else []
                    if len(scopes)!=1 or scopes[0] not in contract['completed_scopes']:
                        raise ValueError('Completed legacy CAMS Silver scope required')
                    hashes=inputs.get(scopes[0],{}).get('source_hashes')
                    if not isinstance(hashes,dict) or not hashes or any(not isinstance(k,str) or not k.startswith('CAMS/EAC4/') or '..' in Path(k).parts or not isinstance(v,str) or len(v)!=64 or any(c not in '0123456789abcdef' for c in v) for k,v in hashes.items()):
                        raise ValueError('Frozen CAMS Silver source inventory is missing or invalid')
                    paths=list(hashes)
                else:
                    paths=source_paths(source_root,kind,args.provider_source,args.legacy_silver,args.start,args.end)
                if not paths:
                    if args.build_id:raise ValueError('Required source unavailable: '+kind)
                    results[kind]={'status':'source_unavailable','files':0};continue
                if not frozen_cams:hashes={str(f.relative_to(source_root)):checksum(f) for f in paths}
                if kind=='cams' and not frozen_cams:
                    from core import archived_source_hashes
                    retained=[entry for previous_key,entry in inputs.items() if previous_key.startswith('cams:')]
                    if any(any(hashes[path]!=digest for path,digest in archived_source_hashes(spark,entry).items()
                               if path in hashes) for entry in retained):
                        # A replaced archive can affect interpolation/NowCast
                        # halos on both sides of a chunk. Without a trustworthy
                        # message-level delta, rebuild all retained CAMS days.
                        from dependencies import require_complete_scope
                        require_complete_scope(inputs,'cams',args.start,args.end,kinds,args.rebuild_dependencies)
                scope=str(args.start)+'/'+str(args.end) if kind in ('cams','providers') else 'full_snapshot'
                stage_kind=(kind+'-'+args.static_phase if kind in ('geography','reference_admin','waqi','emissions') and args.static_phase in ('bronze','silver') else ('cams-'+args.cams_phase if kind=='cams' and args.cams_phase in ('bronze','silver') else kind))
                key=stage_kind+':'+scope+(':'+args.provider_source if kind=='providers' else '')
                fingerprint_args=(hashes,policies,code,scope,args.provider_source if kind=='providers' else None)
                fingerprint=identity(*fingerprint_args,'legacy-v1') if args.legacy_silver else identity(*fingerprint_args)
                if kind=='cams' and args.cams_phase in ('silver','gold'):
                    phase='bronze' if args.cams_phase=='silver' else 'silver'
                    required={s for s in contract['expected_scopes'] if s.startswith('cams-'+phase+':')} if contract else set()
                    if len(required)!=1 or not required.issubset(contract['completed_scopes']):
                        raise ValueError('Complete CAMS '+phase+' scope required before '+args.cams_phase)
                    prior_key=next(iter(required));prior=inputs.get(prior_key,{})
                    prior_start,prior_end=map(date.fromisoformat,prior.get('scope','/').split('/'))
                    if prior_start>args.start or prior_end<args.end or prior.get('source_hashes')!=hashes or prior.get('definition_version')!=code:
                        raise ValueError('CAMS prior stage source or scope mismatch')
                    if args.cams_phase=='silver':bronze_key=prior_key
                    else:silver_key=prior_key
                if kind in ('geography','reference_admin','waqi','emissions') and args.static_phase in ('silver','gold'):
                    needed=kind+('-bronze' if args.static_phase=='silver' else '-silver')+':full_snapshot'
                    prior=inputs.get(needed,{})
                    if not contract or needed not in contract['completed_scopes'] or prior.get('source_hashes')!=hashes or prior.get('definition_version')!=code:
                        raise ValueError('Matching static prior stage required: '+needed)
                    reference_scope='reference_admin-silver:full_snapshot'
                    if args.legacy_silver and kind=='geography' and args.static_phase=='silver' and reference_scope in contract['expected_scopes'] and reference_scope not in contract['completed_scopes']:
                        raise ValueError('Administrative reference Silver must complete before province Silver')
                if (args.static_phase=='gold' or (kind=='cams' and args.cams_phase=='gold')):
                    silver_scopes={s for s in contract['expected_scopes'] if '-silver:' in s} if contract else set()
                    if not silver_scopes or not silver_scopes.issubset(contract['completed_scopes']):
                        raise ValueError('All Silver scopes must finish before Gold')
                if contract and key not in contract['expected_scopes']:raise ValueError('Source scope was not declared in coordinated build')
                timings[kind+'_fingerprint_seconds']=time.monotonic()-t
                geographic_rebuild=kind=='cams' and results.get('geography',{}).get('dependency_change',{}).get('kind') not in (None,'initial','unchanged')
                if args.cams_phase not in ('bronze','silver') and args.static_phase not in ('bronze','silver') and inputs.get(key,{}).get('fingerprint')==fingerprint and not args.force and args.mode!='full' and not geographic_rebuild:
                    if contract and args.legacy_silver and kind=='providers':
                        from legacy_provider import reuse_scope_pin
                        reuse_scope_pin(contract,key,inputs[key])
                    if contract:contract['completed_scopes']=sorted(set(contract['completed_scopes'])|{key})
                    results[kind]={'status':'unchanged_skipped','files':len(paths)};continue
                batch=identity(kind,fingerprint);changed=True;t=time.monotonic();spark._lakehouse_input_files=[]
                if not definition_archived:
                    ids=archive_definition(spark,code,definitions)
                    inputs.setdefault('__definition_versions__',{})[code]=ids
                    definition_archived=True;spark._lakehouse_input_files=[]
                if kind in ('geography','reference_admin','waqi','emissions'):
                    import sources
                    if args.static_phase=='bronze':
                        from static_staging import archive_sources
                        result={'files':archive_sources(spark,root,DATASET[kind],paths,batch)}
                    elif args.static_phase=='silver':
                        from static_staging import restored_sources
                        with restored_sources(spark,inputs[kind+'-bronze:full_snapshot']['files'],hashes) as frozen:
                            if args.legacy_silver:
                                from legacy_workflow import static_silver
                                metadata=json.loads((frozen/DATASET[kind]/'json/vn_provinces_metadata.json').read_text()) if kind=='geography' else None
                                result=static_silver(spark,kind,contract,batch,inputs[kind+'-bronze:full_snapshot']['files'],metadata)
                            else:
                                result=getattr(sources,kind)(spark,frozen,batch)
                    elif args.static_phase=='gold':
                        result=inputs[kind+'-silver:full_snapshot']['result']
                    else:
                        result=getattr(sources,kind)(spark,root,batch)
                elif kind=='cams':
                    import cams
                    result={}
                    if args.cams_phase=='bronze':
                        result=cams.stage_bronze(spark,root,batch,args.start,args.end)
                    elif args.cams_phase=='silver':
                        if args.legacy_silver:
                            from legacy_workflow import cams_silver
                            result=cams_silver(spark,contract,batch,inputs[bronze_key]['slices'],args.start,args.end)
                        else:
                            result=cams.ingest(spark,root,batch,args.start,args.end,bronze_slices=inputs[bronze_key]['slices'])
                    elif args.cams_phase=='combined':
                        result=cams.ingest(spark,root,batch,args.start,args.end)
                    if args.cams_phase in ('gold','combined'):
                        snapshot_args={}
                        if args.cams_phase=='gold' and args.legacy_silver:
                            from legacy_workflow import cams_gold
                            bronze_scopes=[s for s in contract['expected_scopes'] if s.startswith('cams-bronze:')]
                            if len(bronze_scopes)!=1:raise ValueError('Unique CAMS Bronze scope required')
                            t2=time.monotonic();result.update(cams_gold(spark,contract,inputs[silver_key],inputs[bronze_scopes[0]],args.start,args.end,policies))
                        else:
                            if args.cams_phase=='gold':
                                silver_entry=inputs[silver_key]
                                snapshot_args={'cube_snapshot':silver_entry['cube_snapshot'],'grid_snapshot':silver_entry['grid_snapshot']}
                            t2=time.monotonic();result.update(cams.compute(spark,args.start,args.end,policies,**snapshot_args))
                        timings['cams_gold_seconds']=time.monotonic()-t2
                else:
                    if args.legacy_silver:
                        from legacy_provider import ingest
                        result=ingest(spark,source_root,batch,args.start,args.end,policies,args.provider_source,contract,key)
                    else:
                        from provider import ingest
                        result=ingest(spark,source_root,batch,args.start,args.end,policies,args.provider_source)
                if kind=='providers':
                    checked={str(f.relative_to(source_root)):checksum(f) for f in source_paths(source_root,kind,args.provider_source)}
                    if checked!=hashes:raise ValueError('Staged finalized-run inventory changed during build; no publication')
                from core import upsert
                files={r['file_id']:r for r in spark._lakehouse_input_files}
                upsert(spark,'input_file',list(files.values()));spark._lakehouse_input_files=None
                timings[kind+'_processing_seconds']=time.monotonic()-t;results[kind]=dict(status='rebuilt',**result)
                inventory=archive_input_inventory(spark,batch,scope,hashes,code)
                inputs[key]=dict(fingerprint=fingerprint,batch_id=batch,scope=scope,definition_version=code,source_hashes=hashes,**inventory);work.append(kind)
                if kind in ('geography','reference_admin','waqi','emissions') and args.static_phase=='bronze':
                    inputs[key]['files']=result['files']
                if kind in ('geography','reference_admin','waqi','emissions') and args.static_phase=='silver':
                    inputs[key]['result']=result
                if kind=='cams' and args.cams_phase=='bronze':
                    inputs[key]['slices']=result['slices']
                if kind=='cams' and args.cams_phase=='silver':
                    if args.legacy_silver:
                        inputs[key]['result']=result
                    else:
                        from core import snapshot
                        inputs[key].update(cube_snapshot=snapshot(spark,table('cams_cube')),grid_snapshot=snapshot(spark,table('cams_grid')))
                        if not inputs[key]['cube_snapshot'] or not inputs[key]['grid_snapshot']:
                            raise ValueError('Missing CAMS Silver snapshots')
                if kind=='providers':
                    if args.legacy_silver:inputs[key]['legacy_provider_snapshot']=contract['legacy_provider_snapshots'][key]
                    inputs[key]['source_availability']=result.get('availability',dict(status='available',source=args.provider_source,verified_runs=result.get('verified_runs'),quarantined_observations=result.get('quarantined_observations',[]),unmapped_sampling_points=result.get('unmapped_sampling_points',[]),coverage_scope='source_request_points_not_province_wide'))
                    if result.get('location_identity_contract'):inputs[key]['location_identity_contract']=result['location_identity_contract']
                    if result.get('location_migration'):inputs[key]['retained_location_migration']=result['location_migration']
                if contract:contract['completed_scopes']=sorted(set(contract['completed_scopes'])|{key})
            if args.cams_phase in ('bronze','silver') or args.static_phase in ('bronze','silver'):
                counts=validate(spark)
                record=publication(spark,inputs,policies,counts,operation='stage:'+args.build_id,activate=False)
                print('AQ_CAMS_PHASE_STAGED '+encoded({'publication_id':record['publication_id'],'results':results,'timings':timings}),flush=True);return
            if not changed:
                deferred=(args.build_id is not None and args.cams_phase=='gold' and
                          kinds==['cams'] and args.start is not None and args.end is not None)
                if deferred:
                    counts={'_full_validation_deferred_to_activation':True}
                else:
                    from dimensional import validate_relationships
                    validate_relationships(spark)
                    counts=validate(spark)
                if args.build_id and head:
                    publication(spark,inputs,policies,counts,operation='stage:'+args.build_id,activate=False)
                print('AQ_NO_CHANGE '+encoded({'publication_id':head['publication_id'] if head else None,'results':results,'seconds':time.monotonic()-begin,'timings':timings}),flush=True);return
            import analytics
            if 'waqi' in work:results['native_gold']=analytics.native(spark)
            from dimensional import materialize
            from pyspark.sql import functions as F
            datasets=[]
            if 'waqi' in work:datasets.append('waqi/historical')
            if 'cams' in work:datasets.append('CAMS/EAC4')
            if 'providers' in work:
                datasets.extend(['waqi/live'] if args.provider_source=='waqi' else ['api_ninjas/province_air_quality'] if args.provider_source=='api_ninjas' else ['waqi/live','api_ninjas/province_air_quality'])
            affected=[r.series_id for r in spark.table(table('series')).where(F.col('dataset_id').isin(datasets)).select('series_id').collect()]
            if any(k in work for k in ('waqi','cams','providers')):
                years=None
                if 'waqi' not in work and args.start and args.end:
                    years=list(range(args.start.year,(args.end-timedelta(days=1)).year+1))
                    if 'providers' in work:years=sorted(set(years)|{date.fromisoformat(d).year for d in results['providers'].get('affected_dates',[])})
                results['period_gold']=analytics.aggregate(spark,policies['period'],affected,years)
                if 'cams' in work:
                    cams_ids=[r.series_id for r in spark.table(table('series')).where(F.col('dataset_id')=='CAMS/EAC4').select('series_id').collect()]
                    results.update(analytics.metric_aggregates(spark,cams_ids,years))
            if dependency_policy.get('required',{}).get('aggregate_all'):
                results['dependent_period_gold']=analytics.aggregate(spark,policies['period'])
            bounded_cams=(args.build_id is not None and work==['cams'] and
                          not dependency_policy.get('required',{}).get('aggregate_all') and
                          args.cams_phase=='gold' and args.start is not None and args.end is not None)
            timings['dimensional_changes']=materialize(
                spark,work,affected,cams_window=(args.start,args.end) if bounded_cams else None,
                validate_all=not bounded_cams)
            if {str(f.relative_to(HERE.parent)):checksum(f) for f in definitions}!=definition_hashes:raise ValueError('Executable definitions changed during build; replay stable code before publication')
            # The coordinated activation validates every table and relationship
            # once, after all Gold chunks are staged and before moving the pointer.
            counts={'_full_validation_deferred_to_activation':True} if bounded_cams else validate(spark)
            record=publication(spark,inputs,policies,counts,operation='stage:'+args.build_id if args.build_id else 'build',fail_before_pointer=args.fail_before_pointer,activate=not bool(args.build_id))
            print('AQ_REBUILT '+encoded({'publication_id':record['publication_id'],'results':results,'rows':counts,'timings':timings,
                'wall_seconds':time.monotonic()-begin,'driver_max_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                'policy_sha256':identity(policies),'schemas':['aq_silver','aq_gold'],'source_archives_mutated':False}),flush=True)
        finally:spark.stop()

if __name__=='__main__':
    main()
