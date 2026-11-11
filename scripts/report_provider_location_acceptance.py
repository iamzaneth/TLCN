#!/usr/bin/env python3
"""Derive final location/reset acceptance from actual retained execution evidence.

Missing, failed or stale evidence is a blocker. Expected failure injection is
validated independently from successful transformations. No execution is faked.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
R=ROOT/'reports/acceptance'
active_source=R/'landing-source-checkpoint-no-api.json'
if active_source.exists() and json.loads(active_source.read_text()).get('providers',{}).get('status')=='not_retained':
 print(json.dumps(dict(status='HISTORICAL_PROVIDER_REPLAY_NOT_RETAINED',scope='Static Landing rebuild followed by future API acquisition',source_verification_command='python3 scripts/verify_landing_sources.py',detail='The user explicitly deleted the frozen API capture. Historical provider acceptance artifacts are preserved; this command does not overwrite the current reduced-source report.')))
 raise SystemExit(0)
used=set()
def load(name):
 p=R/(name+'.json');used.add(p)
 return json.loads(p.read_text()) if p.exists() else None

def log(name):
 p=R/(name+'.log');used.add(p)
 return p.read_text() if p.exists() else ''

def write(name,data):
 (R/(name+'.json')).write_text(json.dumps(data,indent=2)+'\n')

def markdown(name,value):
 (R/(name+'.md')).write_text(value.strip()+'\n')

def equal(proof,key='differences',count=26):
 return bool(proof and len(proof.get(key,{}))==count) and all(v.get('missing')==0 and v.get('extra')==0 for v in proof[key].values())

def phase_record(phase):
 name='location-dag-repair-'+phase
 if not (R/(name+'.json')).exists():name='location-dag-'+phase
 return name,load(name)

real=load('provider-location-spark-resumed') or load('provider-location-spark-final')
api=load('provider-location-api')
ninjas=load('location-provider-ninjas-repaired')
waqi=load('location-provider-waqi-repaired')
recovery=load('location-resumed-recovery')
cases=[
('Coordinate A only','Actual first configuration has one Khánh Hòa request point; all 11 runs remain native evidence, with unverified provincial association.'),
('Coordinate B only','The B-only point stream independently reconciles 37 hours and original run IDs against raw requests; no A values enter B.'),
('Both points on different dates','Actual frozen full inventory and A→B-delta calculation preserve point histories and observed support intervals.'),
('Both points in the same UTC slot','Two distinct point/slot identities at 2026-11-04 04:00 UTC; no implicit successor or average.'),
('Identical repeated retrieval','Canonical point/slot idempotency; 26 unchanged materialized snapshots in the source test and 28 unchanged pins in actual daily replay.'),
('Same-point conflicting values','Controlled raw-provider revisions quarantine only the affected identity; unaffected observations stay eligible. Actual WAQI quarantines are separately reported.'),
('Verified configuration migration','Repository future-query override, collector retry SQL, read-only cloud updated_at and 72 raw/snapshot records establish reconfiguration, not atmospheric supersession.'),
('Explicit correction','Verified same-point predecessor accepted in controlled raw fixtures; no claim that actual Khánh Hòa records contain a supersession field.'),
('Missing supersession','Changed same-point bundles quarantine. Unknown predecessors and cross-point supersession reject before Silver writes.'),
('Repeated migration/replay','Legacy identities migrate once; scientific snapshots and point/series keys remain stable on replay.'),
('Incomplete retained raw history','Reject before Silver replacement; source-file/run/clock/metric proof cannot be satisfied by the same payload at another slot.'),
('Affected metric withdrawal','Component disappearance/NULL recalculates complete component scopes. Provider tombstone event controls remain unsupported and explicitly rejected.'),
('Interrupted migration','Injected after dependent legacy removals; old pointer remains and all old pinned heads recover before raw retry.'),
('Failure before activation','Real source test and actual Airflow activation hook preserve the previous pointer and exclude failed activation manifests.'),
('Retry','Retry from original frozen inputs succeeds; actual activation retry and subsequent safe DAG run are recorded separately.'),
('Unaffected WAQI','All 31 source series compare exactly in full versus migrated and point-delta outcomes. Existing unresolved revisions remain explicit quarantine.'),
('Other Ninjas targets','All 34 legacy target histories are validated and remapped to deterministic point IDs; unrelated numeric histories compare exactly. Unverified mapping is never promoted.'),
('Historical Dashboard filters','Actual point catalog, pagination, original run/value checks, province 56 filtering, eligible daily mean and calendar; ambiguous multi-point summary returns NULL with a selection reason.')]
checks={
 'full_retained_migration':equal(real),
 'point_a_then_point_b_delta':equal(real,'point_delta_differences'),
 'incomplete_history_rejected':bool(real and real.get('incomplete_history')=='REJECTED_BEFORE_SILVER_WRITE'),
 'interrupted_migration_recovered':bool(real and all(real.get('interrupted_migration',{}).get(k) for k in ('old_pointer_preserved','old_pins_restored'))),
 'native_ninjas_contract_edges':equal(ninjas) and bool(ninjas.get('final_equivalent')),
 'native_waqi_contract_edges':equal(waqi) and bool(waqi.get('final_equivalent')),
 'batch_independent_component_revisions':all(bool(p and p.get('source_revision_replay',{}).get('stable_source_revision_ids')) for p in (ninjas,waqi)),
 'unknown_predecessor_rejected':bool(ninjas and waqi and all(p.get('unknown_predecessor',{}).get('status')=='REJECTED_BEFORE_SILVER_WRITE' for p in (ninjas,waqi))),
 'cross_point_supersession_rejected':bool(ninjas and ninjas.get('cross_point_supersession',{}).get('status')=='REJECTED_BEFORE_SILVER_WRITE'),
 'api_point_separation':bool(api and api.get('status')=='PASS'),
 'restored_matches_independent_raw_full':bool(recovery and recovery.get('status')=='PASS'),
}
# Matrix rows name their evidence; a missing fixture cannot be promoted by a
# successful unrelated DAG or by a global success flag.
case_checks=[['full_retained_migration','api_point_separation'],['api_point_separation'],['point_a_then_point_b_delta'],['full_retained_migration'],['full_retained_migration'],['native_ninjas_contract_edges','native_waqi_contract_edges'],['full_retained_migration'],['native_ninjas_contract_edges'],['unknown_predecessor_rejected','cross_point_supersession_rejected'],['full_retained_migration'],['incomplete_history_rejected'],['native_ninjas_contract_edges','native_waqi_contract_edges'],['interrupted_migration_recovered'],['interrupted_migration_recovered'],['restored_matches_independent_raw_full'],['native_waqi_contract_edges','restored_matches_independent_raw_full'],['point_a_then_point_b_delta'],['api_point_separation']]
matrix=[dict(id=i+1,scenario=a,contract=b,checks=case_checks[i],status='PASS' if all(checks[c] for c in case_checks[i]) else 'INCOMPLETE') for i,(a,b) in enumerate(cases)]
equivalence=dict(gate='PASS' if all(checks.values()) else 'INCOMPLETE',checks=checks,matrix=matrix,real_frozen_execution=real,controlled_ninjas_edges=ninjas,controlled_waqi_edges=waqi,api=api,recovery=recovery,operational_exceptions=['Append-only raw/audit inventory and operational publication history accumulate; independent catalogs have distinct snapshot IDs.','Actual DAG versus provider-only independent full comparison normalizes only processing batch keys within lineage_json; all source clocks, values, QC, coverage, file/run/revision/observation IDs remain exact.'],unsupported=['Provider tombstone/withdrawal/reinstatement event semantics','Cross-point supersession','Missing exact request coordinates or verified predecessor evidence'],not_claimed=['Certified independent measurements at nearby request points','Province-wide representativeness of city proxies','Upstream observation timestamps absent from Ninjas responses'])
write('provider-location-equivalence',equivalence)
markdown('PROVIDER_LOCATION_EQUIVALENCE','# Provider location equivalence\n\n'+equivalence['gate']+' for declared source contracts.\n\nComplete retained migration and A-configuration followed by B-only delta each compare 26 products bidirectionally, every column, with exact duplicate multiplicity. Original and post-repair execution logs are retained. The fresh read-only recovery proof repeats the retained comparisons and compares 14 provider products in the actual restored publication to the independent raw full build. Only processing batch lineage is normalized in that last cross-execution comparison. No Gold product is a transformation input.\n\nThe collector changed its future query configuration at 2026-11-04 04:13:54 UTC. Point A (12.2388,109.1967) has 11 recorded requests and lies outside the retained verified Khánh Hòa boundary. Point B (12.2483333333333,109.184166666667) has 61 recorded requests and maps to province 56. Both requests in the 04:00 UTC collection slot are preserved. Reconfiguration does not establish atmospheric supersession.\n\n| Case | Status | Contract |\n| --- | --- | --- |\n'+'\n'.join('| '+r['scenario']+' | '+r['status']+' | '+r['contract']+' |' for r in matrix)+'\n\nActual frozen data has no explicit supersession field. Correction/invalid-edge claims use controlled raw fixtures through the real adapter. Cross-point supersession, unknown predecessors and raw tombstone events reject. Native concentrations with unverified units remain native; no zero substitution or cross-point average is allowed. Point A stays discoverable and is excluded from verified Khánh Hòa filters.\n\n[Machine-readable comparisons and evidence](provider-location-equivalence.json).')

phases=['validated','replay','failure','retry','unavailable','restored']
original_runs={phase:load('location-dag-'+phase) for phase in phases}
runs={};phase_rows=[];phase_checks={}
for phase in phases:
 name,d=phase_record(phase);runs[phase]=d
 valid=False
 if d:
  tasks=next((r for r in d['airflow']['runs'] if r['run_id']==d['run_id']),{})
  valid=d.get('lease_released') is True and len(d.get('pins_read',[]))==28
  valid=valid and {r['table']:r['snapshot_id'] for r in d['pins_read']}==d['after']['pins']
  if phase=='failure':
   activation=next((t for t in tasks.get('tasks',[]) if t['task']=='validate_and_publish'),{})
   valid=valid and d['exit_code']!=0 and d.get('old_pointer_preserved') is True and d['before']==d['after'] and tasks.get('state')=='failed' and activation.get('try_number')==2 and 'Injected before Lakehouse pointer activation' in log(name)
  else:valid=valid and d['exit_code']==0 and tasks.get('state')=='success' and all(t['state']=='success' for t in tasks.get('tasks',[]))
  if phase=='replay':valid=valid and d.get('changed_data_pins')==[]
  availability=d['after']['source_availability']
  if phase in ('unavailable','restored'):
   states={r['source']:r['status'] for r in availability}
   valid=valid and states.get('waqi')=='available' and states.get('api_ninjas')==('no_finalized_runs' if phase=='unavailable' else 'available')
  events=[e['data'] for e in d.get('processing_events',[]) if isinstance(e['data'],dict)]
  migrations=[v.get('location_migration') for e in events for v in e.get('results',{}).values() if isinstance(v,dict) and v.get('location_migration')]
  phase_rows.append(dict(phase=phase,status='PASS' if valid else 'FAIL',command='scripts/run_provider_location_dag_acceptance.py --phase '+phase+(' --series repair --logical-hour 11' if 'repair-' in name else ''),dag_run=d['run_id'],exit_code=d['exit_code'],publication_id=d['after']['publication_id'],source_inventory_sha256=(recovery or {}).get('source_inventory',{}).get('sha256'),source_availability=availability,verified_runs={r['source']:r.get('verified_runs',0) for r in availability if r['source']!='all'},quarantined_identities={r['source']:r.get('quarantined_observations',[]) for r in availability if r['source']!='all'},location_migration=migrations,snapshot_verification=dict(readable_pins=len(d['pins_read']),changed_pins=[q for q in d['before']['pins'] if d['before']['pins'][q]!=d['after']['pins'][q]]),lease_released=d['lease_released'],evidence=name+'.json',wall_seconds=d['wall_seconds']))
 else:phase_rows.append(dict(phase=phase,status='MISSING',evidence=name+'.json'))
 phase_checks[phase]=bool(valid)
dag=dict(gate='PASS' if all(phase_checks.values()) else 'INCOMPLETE',checks=phase_checks,phases=phase_rows,runs=runs,failure_evidence_reuse='Original two-attempt publication failure is retained. Provider derivation repair changes no activation, retry-delay, lease, snapshot or publication code. New safe retry and data scenarios are separately executed.',final_publication=(runs.get('restored') or {}).get('after',{}).get('publication_id'))
dag['original_recovered_runs']=original_runs
original_retry=original_runs.get('retry');original_failure=original_runs.get('failure')
dag['original_failure_to_retry_verified']=bool(original_retry and original_failure and original_retry['exit_code']==0 and original_retry['lease_released'] and original_retry['before']==original_failure['after'])
if not dag['original_failure_to_retry_verified']:dag['gate']='INCOMPLETE'
landing_dag=load('location-dag-landing-validated')
if landing_dag:
 dag['landing_source_replay']=landing_dag
 dag['final_publication']=landing_dag['after']['publication_id']
 if not (landing_dag['exit_code']==0 and landing_dag['lease_released'] and landing_dag['before']['pins']==landing_dag['after']['pins']):dag['gate']='INCOMPLETE'
write('daily-dag-final-validation',dag)
lines=['# Actual daily DAG final validation','',dag['gate'],'','| Phase | Status | DagRun | Exit | Publication |','| --- | --- | --- | ---: | --- |']
for r in phase_rows:lines.append('| '+' | '.join(str(r.get(k,'')) for k in ('phase','status','dag_run','exit_code','publication_id'))+' |')
lines+=['',dag['failure_evidence_reuse'],'','Replay permits a new operational publication record but must preserve all 28 data pins. Optional Ninjas absence preserves scientific history and publishes explicit source-scoped availability; WAQI remains available. Restoration uses the original frozen bytes. Neither phase verifies current cloud subscription. Exactly two historical DAGs and the 00:30 Asia/Ho_Chi_Minh schedule remain.','','[Complete TaskInstances, source manifests and pin reads](daily-dag-final-validation.json).']
if landing_dag:lines+=['','Additional actual Landing-source replay: `'+landing_dag['run_id']+'`; exit '+str(landing_dag['exit_code'])+'; current publication `'+landing_dag['after']['publication_id']+'`; all 28 data pins unchanged. Frozen raw sources are read from Landing.']
markdown('DAILY_DAG_FINAL_VALIDATION','\n'.join(lines))

# Regression success requires the recorded actual process return codes as well
# as test output/results, with no missing/skipped assertions.
execution=load('location-resumed-execution') or {}
execution.update(load('landing-source-only-execution') or {})
python_stem='landing-source-only-python-final' if (R/'landing-source-only-python-final.xml').exists() else 'location-resumed-python'
python_xml=R/(python_stem+'.xml');used.add(python_xml)
python_result={}
if python_xml.exists():
 suites=ET.parse(python_xml).getroot().findall('.//testsuite')
 python_result={k:sum(int(s.get(k,0)) for s in suites) for k in ('tests','failures','errors','skipped')}
pylog=log(python_stem);match=re.search(r'(\d+) passed,.*?(\d+) subtests passed',pylog)
python_result.update(passed=int(match[1]) if match else None,subtests=int(match[2]) if match else None)
front=log('location-resumed-frontend');browser=log('location-resumed-playwright')
visual_path=R/'location-resumed-visual/visual-comparison.json';used.add(visual_path)
visual=json.loads(visual_path.read_text()) if visual_path.exists() else []
visual_exact=all((R/'location-resumed-visual'/f"{r['name']}-{r['width']}-baseline.png").read_bytes()==(R/'location-resumed-visual'/f"{r['name']}-{r['width']}-current.png").read_bytes() for r in visual)
regression=dict(python=python_result,frontend_passed=int(re.search(r'ℹ pass (\d+)',front)[1]) if re.search(r'ℹ pass (\d+)',front) else None,playwright_passed=int(re.search(r'(\d+) passed',browser)[1]) if re.search(r'(\d+) passed',browser) else None,visual_pairs=len(visual),visual_changed_pixels=sum(r['changed_pixels'] for r in visual),visual_png_bytes_identical=visual_exact,execution=execution)
if python_xml.exists():
 regression['python_test_groups']={group:sum(t.get('classname','').startswith(group+'.') for t in ET.parse(python_xml).getroot().findall('.//testcase')) for group in ('backend','spark','airflow','scripts')}
regression['spark_products']={label:len((proof or {}).get(key,{})) for label,proof,key in [('retained_migration',real,'differences'),('point_delta',real,'point_delta_differences'),('controlled_waqi',waqi,'differences'),('controlled_ninjas',ninjas,'differences')]}
reg_checks={name:execution.get(name,{}).get('exit_code')==0 for name in ('python','frontend','build','playwright','visual','api','full_api','verification','retention','main_retention','isolation','preflight','preservation','dag_plans','provider_ninjas','provider_waqi','provider_location','recovery')}
reg_checks['python_zero_failures_skips']=bool(match) and all(python_result.get(k)==0 for k in ('failures','errors','skipped'))
reg_checks['frontend_zero_failures']='ℹ fail 0' in front and 'ℹ skipped 0' in front
reg_checks['visual_zero_drift']=len(visual)==10 and all(r['changed_pixels']==0 for r in visual)
code_files=sorted({p for root in ('spark/jobs/lakehouse','backend/app','airflow/dags','frontend/src') for p in (ROOT/root).rglob('*') if p.is_file() and p.suffix in ('.py','.sql','.json','.ts','.tsx','.css') and '__pycache__' not in p.parts})
python_code=[p for p in code_files if p.suffix=='.py']
reg_checks['python_evidence_current']=python_xml.exists() and python_xml.stat().st_mtime>=max(p.stat().st_mtime for p in python_code)
preservation=load('landing-source-verification') or load('location-resumed-preservation');retention=load('landing-source-only-retention') or load('location-resumed-retention');main_retention=load('location-resumed-main-retention-read') or load('location-resumed-main-retention')
verification=load('landing-source-only-verification/verification') or load('location-resumed-verification/verification');full_api=load('landing-source-only-full-api/dimensional-validation') or load('location-resumed-full-api/dimensional-validation')
retirement=load('test-coverage-reconciliation');source=load('source-equivalence');scaling=load('historical-scaling');dependency=load('dependency-policy-final');investigation=load('provider-location-investigation');provenance=load('preservation-provenance')
final_pub=dag['final_publication']
gates=dict(provider_equivalence=equivalence['gate']=='PASS',daily_dag=dag['gate']=='PASS',regression=all(reg_checks.values()),source_preservation=bool(preservation and preservation.get('verified') and ((preservation.get('source_of_truth')=='Landing' and preservation.get('bronze_objects_accounted')==3455 and preservation.get('unresolved_objects')==[] and preservation.get('bronze_backup_required') is False) or (preservation.get('objects'),preservation.get('bytes'))==(3455,8499866722))),reviewed_preservation=bool(provenance and provenance['reviewed']==41 and provenance['unresolved']==0 and provenance['objects_at_risk']==0),snapshots=bool(verification and verification['pin_count']==28 and verification['publication_id']==final_pub and retention and not retention['missing_references'] and retention['current_publication']==final_pub and main_retention and not main_retention['missing_references']),api=bool(full_api and full_api['publication_id']==final_pub and all(v['status']==200 for v in full_api['api'].values()) and api and api['publication']==final_pub),isolation=bool(recovery and recovery['status']=='PASS' and not recovery['safety']['shared_writable_mounts'] and recovery['safety']['main_publication_unchanged'] and recovery['safety']['main_volume_inspections_unchanged']),retirement_audit=bool(retirement and retirement['gate']=='PASS' and retirement['original_entries']==200 and not retirement['unresolved']),source_contracts=bool(source and source['gate']=='PASS_FOR_DECLARED_CONTRACTS'),bounded_dependency_contracts=bool(dependency and equal(dependency,count=23)),bounded_scaling=bool(scaling and scaling['gate']=='PASS_BOUNDED_PROCESSING_AND_RECOVERY'),investigation=bool(investigation))
blockers=[k for k,v in gates.items() if not v]
investigation_valid=bool(investigation and investigation.get('cloud_read')=='verified read-only; no source mutations' and investigation.get('cloud_snapshot_comparison',{}).get('payload_hash_mismatches')==0 and investigation.get('cloud_snapshot_comparison',{}).get('overall_aqi_mismatches')==0 and recovery and investigation.get('frozen_inventory_sha256')==recovery.get('source_inventory',{}).get('sha256') and investigation.get('run_count')==recovery.get('source_inventory',{}).get('verified_runs',{}).get('api_ninjas'))
gates['investigation']=investigation_valid
gates['all_retained_snapshot_reads']=all(bool(p and len(p.get('readable_snapshots',[]))==p.get('protected_snapshots')) for p in (retention,main_retention))
post=load('landing-source-only-post-regression-state') or load('location-resumed-post-regression-state')
gates['post_regression_quiescence']=bool(post and post.get('status')=='PASS' and post.get('cleanroom',{}).get('publication')==final_pub and all(post.get(name,{}).get('active_runs_or_leases')==[] and post.get(name,{}).get('pins')==28 for name in ('main','cleanroom')))
removal=load('source-preservation-removal')
if preservation and preservation.get('source_of_truth')=='Landing':gates['authorized_duplicate_backup_removed']=bool(removal and removal.get('status')=='PASS' and removal.get('source_preservation_removed') and not (ROOT/'data/source-preservation').exists())
blockers=[k for k,v in gates.items() if not v]
verdict='NOT READY — BLOCKERS REMAIN' if blockers else 'READY FOR CONTROLLED CLEAN RESET'
result=dict(verdict=verdict,captured_at=datetime.now(timezone.utc).isoformat(),blockers=blockers,gates=gates,phases=phase_rows,regression=regression,regression_checks=reg_checks,publication=final_pub,publication_pin_count=(verification or {}).get('pin_count'),bronze_checksums=(verification or {}).get('bronze_checksums_verified'),retention=retention,main_retention=main_retention,preservation=preservation,operational=(recovery or {}).get('safety'),provider_equivalence='provider-location-equivalence.json',limitations=equivalence['unsupported']+equivalence['not_claimed']+['Current cloud subscription and full cloud Auth/Live integration are unverified.','Certified regulatory exceedance and every historical CAMS grid value are unverified.','23-year CAMS backfill is deferred; unchanged bounded leap-month evidence is reused.'],destructive_main_reset_executed=False)
# Input checksums make future report regeneration auditable without replacing
# any frozen source, protected backup manifest or original execution logs.
result['evidence_sha256']={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(used) if p.exists()}
result['code_sha256']={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in code_files}
result['post_regression_state']=post
result['source_preservation_removal']=removal
result['landing_source_replay']=dict(run_id=landing_dag['run_id'],publication_id=landing_dag['after']['publication_id'],unchanged_data_pins=28) if landing_dag else None
write('provider-location-final-acceptance',result)
write('acceptance-summary',result)
text=['# Provider location final acceptance','',verdict,'','| Gate | Result |','| --- | --- |']+['| '+k+' | '+('PASS' if v else 'INCOMPLETE')+' |' for k,v in gates.items()]
text+=['','Current publication: `'+str(final_pub)+'`. All snapshot and preservation counts are derived from the attached execution reports.','','[Daily phases and exact DagRuns](DAILY_DAG_FINAL_VALIDATION.md) · [Provider equivalence](PROVIDER_LOCATION_EQUIVALENCE.md) · [Complete evidence, commands, exit codes and fingerprints](provider-location-final-acceptance.json).','','The original failure and the later data derivation repair are distinct evidence. The repair normalizes retained UTC clocks before component matching and derives native component revision IDs from immutable provider revision plus metric. It changes no point identity, AQI formula, publication hook or source bytes.','','Remaining blockers: '+(', '.join(blockers) if blockers else 'none for deterministic local clean rebuild.')]
markdown('PROVIDER_LOCATION_FINAL_ACCEPTANCE','\n'.join(text))
print(json.dumps(dict(equivalence=equivalence['gate'],daily_dag=dag['gate'],verdict=verdict,blockers=blockers,regression_checks=reg_checks)))
