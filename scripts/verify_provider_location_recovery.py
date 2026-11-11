#!/usr/bin/env python3
"""Read-only recovery evidence from retained catalogs, raw inputs and Airflow.

No source, catalog, lease or task state is mutated. Independent fixture catalogs
are read at their published pins; their Spark transformations are not repeated.
"""
import collections
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'backend'), str(ROOT/'spark/jobs/lakehouse')]
from app.repositories.gold.client import TrinoClient
from app.repositories.history import HistoryRepository
import core

R = ROOT/'reports/acceptance'
CMD = ['docker','compose','-f',str(ROOT/'.local/cleanroom-rebuild/compose.json'),'-p','aq-cleanroom-cleanroom-rebuild']

def read(name):
    return json.loads((R/(name+'.json')).read_text())

def scalar(client, sql):
    return client.query(sql)[0]['n']

def pinned(table, pins):
    return table.replace('nessie.', 'iceberg.', 1)+' FOR VERSION AS OF '+str(pins[table])

def compare(client, left, right):
    return dict(missing=scalar(client,'SELECT count(*) n FROM (('+left+') EXCEPT ALL ('+right+'))'),
                extra=scalar(client,'SELECT count(*) n FROM (('+right+') EXCEPT ALL ('+left+'))'))

def main(compare_only=False):
    client = TrinoClient('http://172.20.0.8:8080', timeout=120)
    h = HistoryRepository(client); head = h.resolve()
    record = dict(captured_at=datetime.now(timezone.utc).isoformat(), publication=head['publication_id'])
    evidence = read('provider-location-spark-resumed') if (R/'provider-location-spark-resumed.json').exists() else read('provider-location-spark-final')
    raw = ROOT/'.local/cleanroom-rebuild/supabase-sync/full-day-20261105/provider-manifests'
    host_raw = ROOT/'data/landing/providers/full-day-20261105/provider-manifests'
    inventory = json.loads((raw/'inventory.json').read_text())
    digest = core.checksum(raw/'inventory.json')
    assert digest == read('location-task-baseline')['inventory_sha256']
    assert core.checksum(host_raw/'inventory.json')==digest
    counts = collections.Counter(); payloads = 0
    for run in inventory['runs']:
        manifest_path = raw/run['manifest_relative_path']
        assert core.checksum(manifest_path) == run['manifest_sha256']
        assert core.checksum(host_raw/run['manifest_relative_path'])==run['manifest_sha256']
        manifest = json.loads(manifest_path.read_text())
        for item in manifest['records']:
            if item.get('raw_object_path'):
                assert core.checksum(raw/item['raw_object_path']) == item['payload_sha256']
                assert core.checksum(host_raw/item['raw_object_path']) == item['payload_sha256']
                payloads += 1
        counts[run['source']] += 1
    record['source_inventory'] = dict(sha256=digest, verified_runs=dict(counts), payloads_verified=payloads,host_frozen_copy_verified=True,host_root=str(host_raw))
    inputs = json.loads(head['inputs_json'])
    definition = core.identity({str(p.relative_to(core.HERE.parent)):core.checksum(p) for p in core.definition_files()})
    assert all(inputs[k]['definition_version']==definition for k in inputs if k.startswith('providers:') and not k.endswith(':all'))
    record['current_definition_version'] = definition
    # Both original 26-product proofs remain exactly readable in their retained
    # independent catalogs. Compare all columns, preserving duplicate counts.
    ns = evidence['reference_namespace']
    full = client.query('SELECT snapshots_json FROM iceberg.'+ns+'.g_publication WHERE publication_id=\''+evidence['full_publication']+'\'')[0]
    fullpins = json.loads(full['snapshots_json'])
    def fixture(name, namespace):
        return 'nessie.'+namespace+'.'+('s_' if name in core.SILVER else 'g_')+core.PHYSICAL.get(name,name)
    record['retained_equivalence'] = {}
    for label, namespace in [('migration',evidence['incremental_namespace']),('point_delta',evidence['point_delta']['namespace'])]:
        p = client.query('SELECT snapshots_json FROM iceberg.'+namespace+'.g_current')[0]
        pins = json.loads(p['snapshots_json']); result = {}
        for name in evidence['differences']:
            result[name] = compare(client,'SELECT * FROM '+pinned(fixture(name,namespace),pins),
                                   'SELECT * FROM '+pinned(fixture(name,ns),fullpins))
        record['retained_equivalence'][label] = result
        assert len(result)==26 and all(v==dict(missing=0,extra=0) for v in result.values())
    # Compare the actual restored DAG's provider products to the independent
    # raw full build. Only processing-batch fields in lineage differ; retain and
    # compare every scientific identifier, clock, raw file and revision field.
    full_series = 'SELECT series_id FROM '+pinned(fixture('series',ns),fullpins)
    main_series = 'SELECT series_id FROM '+pinned('nessie.aq_silver.series',head['snapshots'])+" WHERE dataset_id IN ('waqi/live','api_ninjas/province_air_quality')"
    provider_names = ['series','location','observation','aqi_hourly','aqi_daily','aqi_period','metric_period','dim_series','dim_location','fact_pollutant_measurement','fact_environmental_measurement','fact_pollutant_iaqi','fact_data_quality','fact_regulatory_exceedance']
    def normalize(value):
        if isinstance(value,dict):return {k:normalize(v) for k,v in value.items() if k!='batch'}
        if isinstance(value,list):return [normalize(v) for v in value]
        return value
    def content(query):
        rows=client.query(query)
        for row in rows:
            if 'lineage_json' in row:row['lineage_json']=normalize(json.loads(row['lineage_json']))
        return collections.Counter(core.encoded(row) for row in rows)
    provider = {}
    for name in provider_names:
        physical=core.table(name)
        left='SELECT * FROM '+pinned(physical,head['snapshots'])
        right='SELECT * FROM '+pinned(fixture(name,ns),fullpins)
        if name in ('location','dim_location'):
            left+=' WHERE location_id IN (SELECT location_id FROM '+pinned('nessie.aq_silver.series',head['snapshots'])+' WHERE series_id IN ('+main_series+'))'
            right+=' WHERE location_id IN (SELECT location_id FROM '+pinned(fixture('series',ns),fullpins)+')'
        else:
            left+=' WHERE series_id IN ('+main_series+')';right+=' WHERE series_id IN ('+full_series+')'
        a=content(left);b=content(right)
        provider[name]=dict(rows=sum(a.values()),reference_rows=sum(b.values()),missing=sum((a-b).values()),extra=sum((b-a).values()))
    record['restored_vs_independent_full'] = provider
    record['operational_comparison_exceptions'] = ['Only processing batch keys inside lineage_json normalized; all other lineage fields compared exactly.', 'Append-only input_file/change_event inventories and publication metadata accumulate execution history.', 'Non-provider CAMS/native station/emission products are absent from the provider-only full fixture; unchanged actual publication pins prove preservation instead.']
    if not all(not d['missing'] and not d['extra'] for d in provider.values()):
        record['status']='FAIL'
        (R/'location-resumed-recovery-mismatch.json').write_text(json.dumps(record,indent=2)+'\n')
        raise AssertionError(provider)
    if compare_only:
        record['status']='PASS'
        (R/'location-resumed-provider-comparison.json').write_text(json.dumps(record,indent=2)+'\n')
        print(json.dumps(dict(status='PASS',publication=head['publication_id'],provider_products=len(provider))))
        return
    runs={phase:read('location-dag-'+('repair-' if (R/('location-dag-repair-'+phase+'.json')).exists() else '')+phase) for phase in ['validated','replay','failure','retry','unavailable','restored']}
    stable=[q for q in head['snapshots'] if not q.endswith(('.input_file','.change_event'))]
    assert len(stable)==26
    # The original failure proved activation safety before a provider-only
    # derivation repair. It is retained separately from current-data replays.
    assert all(r['after']['pins'][q]==runs['validated']['after']['pins'][q] for phase,r in runs.items() if phase!='failure' for q in stable)
    record['unchanged_scientific_pins_across_scenarios']=len(stable)
    landing_run=R/'location-dag-landing-validated.json'
    if landing_run.exists():
        landing=json.loads(landing_run.read_text())
        assert landing['exit_code']==0 and landing['after']['pins']==runs['restored']['after']['pins']
        assert landing['after']['publication_id']==head['publication_id']
        record['landing_source_dag']=dict(run_id=landing['run_id'],publication=head['publication_id'],unchanged_data_pins=28)
    else:assert runs['restored']['after']['publication_id']==head['publication_id']
    code=(ROOT/'scripts/capture_dimensional_airflow.py').read_text()
    output=subprocess.check_output(CMD+['exec','-T','airflow-scheduler','python'],input=code,text=True)
    airflow=json.loads(output[output.index('{\n'):]);record['airflow']=airflow
    assert airflow['build_lease'] is None
    assert not any(r['state'] in ('running','queued') for r in airflow['runs'])
    for phase,d in runs.items():
        actual=next(r for r in airflow['runs'] if r['run_id']==d['run_id'])
        assert actual['state']==('failed' if phase=='failure' else 'success')
        if phase=='failure':
            task=next(t for t in actual['tasks'] if t['task']=='validate_and_publish')
            assert task['state']=='failed' and task['try_number']==2
            assert 'Injected before Lakehouse pointer activation' in (R/'location-dag-failure.log').read_text()
        else:assert all(t['state']=='success' for t in actual['tasks'])
    # Main project: read-only comparison to the prior checkpoint.
    main=HistoryRepository(TrinoClient('http://127.0.0.1:8083',timeout=120)).resolve()
    baseline=read('operational-final')
    assert main['publication_id']==baseline['main_publication']
    reset=read('location-resumed-reset-plan');old=read('location-reset-plan')
    volumes={v['name']:v['inspect'] for v in reset['volumes']}
    assert all(volumes[v['name']]==v['inspect'] for v in old['volumes'])
    assert reset['active_runs_or_leases']==[]
    sys.path.insert(0,str(ROOT/'scripts'))
    from verify_landing_sources import verify_checkpoint
    landing_sources=verify_checkpoint()
    manifest=core.checksum(ROOT/'reports/acceptance/landing-source-only/retired-bronze-sha256-manifest.json')
    assert manifest==read('location-task-baseline')['protected_manifest_sha256']
    active=subprocess.check_output(['docker','ps','--format','{{.Names}} {{.Image}}'],text=True)
    assert not any('air-quality-spark:' in line and not line.split()[0].endswith(('-spark-master-1','-spark-worker-1')) for line in active.splitlines()),'An unowned Spark task container is still running'
    # Inspect every running JVM/container; Spark master/worker daemons are not
    # application writers. DockerOperator task containers must also be absent.
    processes={}
    for project in ['air-quality-lakehouse','aq-cleanroom-cleanroom-rebuild']:
        ids=subprocess.check_output(['docker','ps','-q','--filter','label=com.docker.compose.project='+project],text=True).split()
        for identifier in ids:
            processes[identifier]=subprocess.check_output(['docker','top',identifier,'-eo','pid,comm,args'],text=True)
    assert not any('org.apache.spark.deploy.SparkSubmit' in p or 'CoarseGrainedExecutorBackend' in p for p in processes.values())
    record['safety']=dict(main_publication=main['publication_id'],main_publication_unchanged=True,main_volume_inspections_unchanged=True,historical_manifest_sha256=manifest,landing_sources=landing_sources,bronze_backup_required=False,main_active_runs_or_leases=[],cleanroom_lease=None,active_containers=active.splitlines(),container_processes=processes,shared_writable_mounts=read('location-resumed-isolation')['shared_writable_mounts'])
    assert record['safety']['shared_writable_mounts']==[]
    record['status']='PASS'
    (R/'location-resumed-recovery.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps(dict(status='PASS',publication=head['publication_id'],retained_comparisons='2 x 26 products',restored_provider_products=len(provider),source_inventory=record['source_inventory'])))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare-only',action='store_true',help='Pinned content checks only; no claim about active writer state')
    main(parser.parse_args().compare_only)
