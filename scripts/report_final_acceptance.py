#!/usr/bin/env python3
"""Rebuild aggregate acceptance reports from preserved executable evidence."""
from pathlib import Path
import json,re,datetime,statistics
R=Path(__file__).resolve().parents[1]/'reports/acceptance'
def read(n):return json.loads((R/(n+'.json')).read_text())
def save(n,x):(R/(n+'.json')).write_text(json.dumps(x,indent=2)+'\n')
def md(n,s):(R/(n+'.md')).write_text(s.strip()+'\n')
a=read('source-equivalence-final');w=read('provider-waqi-partial-final');n=read('provider-ninjas-partial-final');c=read('cams-correction-spark')
proof={'native_csv_and_emissions':a,'waqi':w,'api_ninjas':n,'cams':c}
assert a['final_raw_inventory_equivalent'] and w['final_equivalent'] and n['final_equivalent']
assert all(not d['missing'] and not d['extra'] for x in proof.values() for d in x['differences'].values())
labels=['First ingestion','Unchanged replay','New observation','Existing correction','Component-only correction','Overall AQI correction','Late arrival','Timestamp correction','Withdrawal/tombstone','One metric disappears','Last eligible day withdrawn','Source-specific empty availability','Missing finalized provider run','Explicit supersession','Conflicting revisions','Cross-batch quarantine','Reinstatement','CAMS source replacement','Climate TRACE correction','Duplicate raw replay','Failure after Bronze','Failure after Silver','Failure before activation','Concurrent source updates']
notes=[
'Raw CSV and frozen provider JSON adapters; fresh namespaces, no precomputed Gold inputs.',
'Raw native CSV snapshots unchanged; monthly replay is separately reported under Gate D.',
'Native CSV plus provider delta-only inventories.',
'Native full-source replacement and explicit provider supersession.',
'Component signature changes propagate even when overall is unchanged.',
'Native overall remains independent of IAQI/concentrations.',
'Native CSV and WAQI late prior-local-day actual observations.',
'Native CSV replacement supported; provider cross-identity timestamp migration rejects before Silver writes (no authoritative migration contract).',
'Authoritative native CSV scope removes observations/aggregates; raw-provider tombstone controls reject before Silver writes pending a source contract.',
'Complete component scope reconciliation removes stale materialized metrics.',
'Native source withdrawal recomputes month/year; unaffected station retained.',
'Optional Ninjas records operational absence, retains existing history; required WAQI absence rejects the candidate.',
'Frozen manifests enforce finalized run/checksum contracts; absence does not fabricate observations.',
'Explicit predecessor graph accepted for the same source observation identity.',
'No arbitrary collection-time precedence; affected identity quarantined, unaffected data retained.',
'Persistent quarantine evidence agrees for delta-only batches and full frozen inventory.',
'Native authoritative replacement reinstates values with retained raw/audit history; provider tombstone/reinstatement contract remains unsupported and rejected.',
'Actual original GRIB message replaced, independently verified +10 ug/m3; complete bounded dependent rebuild equals full calculation. Partial replacement rejects.',
'Signed quantities, hierarchy levels and unknown-unit NULL semantics retained.',
'Raw CSV duplicate and frozen raw retries; full/delta equality includes lineage.',
'Actual immutable Bronze archive retained; restore/retry from raw.',
'Silver partial work recovered from old pins then reprocessed from raw.',
'Failure hook runs before pointer activation; old evidence key says after_activation but injected boundary is explicitly BEFORE activation.',
'Real shared Airflow metadata lease rejects competing source update and leaves owner unchanged.'
]
rows=[dict(id=i+1,scenario=label,status='SUPPORTED_PASSED' if i not in (7,8,11,12,14,15,16,17) else ('CORRECTLY_QUARANTINED' if i in (14,15) else 'SUPPORTED_WITH_EXPLICIT_REJECTION_OR_AVAILABILITY_CONTRACT'),detail=notes[i]) for i,label in enumerate(labels)]
source=dict(gate='PASS_FOR_DECLARED_CONTRACTS',matrix=rows,execution=proof,concurrency=read('writer-coordination'),unsupported_source_contracts=['Provider cross-identity timestamp migration','Provider withdrawal/reinstatement event semantics; nonempty mutation controls explicitly rejected'],failed=[],not_tested=['Current API Ninjas subscription/cloud acquisition; frozen real records and deterministic raw fixtures are distinct'],comparison='26 tables bidirectional exact values/keys/units/QC/coverage/relationships/lineage. Audit history retained, full final input IDs subset of accumulated immutable raw history. Snapshot IDs are catalog-local; 28-pin completeness validated, no cross-catalog ID equality required.')
save('source-equivalence',source)
md('SOURCE_EQUIVALENCE','''# Raw-source equivalence

PASS for declared contracts. Unsupported provider timestamp migrations and withdrawal/reinstatement controls are explicitly rejected; their external semantics are not invented. This is a raw-adapter → immutable Bronze → Silver → dimensional Gold → validation/publication test, beyond projection equivalence.

'''+source['comparison']+'''

| # | Scenario | Result / scope |
| --- | --- | --- |
'''+ '\n'.join(f"| {r['id']} | {r['scenario']} | {r['detail']} |" for r in rows)+'''

Executable programs: `spark/jobs/lakehouse/tests/source_equivalence_integration.py`, `provider_equivalence_integration.py`, `cams_correction_integration.py`, using `scripts/run_acceptance_spark.py` under the shared whole-build lease. Native CSV has 19 recorded executions; WAQI has 12 raw batches, Ninjas 11. Each final independent full build compares 26 tables in both directions with zero differences. Empty analytical products are compared too. Test data is generated/frozen raw source content, never copied Gold output. The CAMS replacement uses actual available GRIB messages and all twenty fields.

Only append-only raw/audit inventory histories differ intentionally. Their immutable identities and evidence inclusion are checked. All observation and Gold lineage fields are exact in the final provider runs. Invalid optional components preserve valid native overall AQI42; fractional IAQI12.5 is preserved; unverified physical concentrations stay NULL. HTTP failures preserve raw evidence and never become zero/forward-filled observations.

See [machine-readable matrix and original execution records](source-equivalence.json), [CSV execution](source-equivalence-final.json), [WAQI](provider-waqi-partial-final.json), [Ninjas](provider-ninjas-partial-final.json), [CAMS correction](cams-correction-spark.json), [writer coordination](writer-coordination.json). A source-specific unsupported contract is not counted as a supported operation. Current external subscription availability is not verified by frozen fixtures.
''')
b=read('dependency-policy-final');assert all(not v['missing'] and not v['extra'] for v in b['differences'].values())
dep=dict(gate='PASS_FOR_BOUNDED_SUPPORTED_DEPENDENCIES',spark=b,unit_evidence='python-final.xml',supported=['Unchanged replay','Bounded complete CAMS-only geography/metadata rebuild without retained live-provider mapping','Spatial weights recomputed from candidate geometry','Spatial coverage policy recomputed with full retained CAMS scope'],unit_tested_rejections=['Province identity change','Boundary component change','Administrative mapping change','Invalid reference','Incomplete scope','History exceeding 31 days','Unknown AQI method','Changed numerical implementation under same method identity','Unit-conversion and regulatory contract changes'],limitations=['Provider remapping after geographic changes is rejected, not implemented','New scientific methods require independent numerical validation and a new explicit migration; code change is not implicit permission','Daily-provider policy migration is explicitly rejected: a date-covering request cannot prove all retained providers are available/rebuilt. Period-policy planning is unit tested; actual changed-policy Spark proof is spatial coverage .95 to 1.0'],graph=['Raw geography → Silver geography/location → spatial weights → CAMS metric stage and model AQI hourly/daily → monthly/yearly sufficient statistics → dimensions + nine analytical facts + quality/regulatory evidence → validated 28-pin atomic publication','Provider coordinate/mapping changes are guarded separately; Dashboard filters read pinned admin/boundary/location dimensions'])
location_path=R/'provider-location-equivalence.json'
location=json.loads(location_path.read_text()) if location_path.exists() else {}
if location.get('gate')=='PASS':
 dep['provider_location_migration']=dict(gate='PASS',evidence='provider-location-equivalence.json')
else:
 dep['actual_daily_dag_blocker']=read('provider-location-conflicts')
 dep['gate']='BLOCKED_REAL_PROVIDER_LOCATION_MIGRATION'
save('dependency-invalidation',dep)
md('DEPENDENCY_INVALIDATION','''# Geographic and method dependencies

'''+('Verified API Ninjas request-point migration: see PROVIDER_LOCATION_EQUIVALENCE.md. ' if location.get('gate')=='PASS' else 'BLOCKED for the actual API Ninjas location migration. ')+'''Bounded supported CAMS dependencies passed and unsupported migrations fail closed. This is a bounded full dependent rebuild over the declared retained scope.

'''+ '\n\n'.join(dep['graph'])+'''

Deterministic identity/content fingerprints distinguish unchanged, metadata-only, geometry, province identity, boundary-component and administrative-mapping changes. File modification time is not authoritative. Invalid geometry rejects before Silver replacement. Identity/component/mapping migrations are unsupported and reject. Changed provider coordinates/mappings reject before writes; geometry changes with retained live-provider history reject until a complete remapping contract exists.

Actual source-backed Spark proof changed one province geometry, rejected a partial update, injected failure after geographic writes while preserving the old pointer, recovered old pins, rebuilt all bounded dependent products, and published successfully. Spatial-cache identities increased from34 to35 because old weights remain immutable for audit. Candidate measurements use candidate fingerprints. A spatial coverage update from0.95 to1.0 reduced eligible province-days from34 to18. The final candidate equals an independent full source build across23 products with zero bidirectional differences. New exact provider request configurations have a separate complete retained-history identity contract; they never remap or supersede an existing point implicitly.

A dependent request must explicitly enable `--rebuild-dependencies`, include CAMS and cover the complete retained interval, which must be at most31 days. Larger histories and missing retained scopes reject. A changed CAMS archive also requires the complete retained dependent scope, including interpolation halos. No mixed geography is activated.

Scientific implementation fingerprints protect the AQI engine/model/reference, physics, spatial and wind code. Existing publications migrate this guard only through matching immutable archived definitions. Unknown method names, changed numerical code under the same identity, implicit collection-time precedence, unit conversion contracts and regulatory contracts reject. Retained publication pins preserve previous method/policy semantics. Period-policy changes plan complete aggregate recomputation. Daily-provider policy migrations reject because date coverage alone cannot prove every retained provider has complete available raw history. Both decisions have unit evidence; only the spatial-coverage update is a changed-policy Spark proof.

See [machine-readable results and limits](dependency-invalidation.json), [actual Spark execution](dependency-policy-final.json), [raw CAMS replacement](cams-correction-spark.json), and the complete [Python assertions](python-final.xml).
''')
s=read('scaling-final-validation');event=read('scaling-reference-metrics');query=read('scaling-query-metrics');assert s['recovery_verified'] and s['chunks_complete']
assert all(not v['missing'] and not v['extra'] for v in s['differences'].values())
days=(datetime.date(2026,1,1)-datetime.date(2003,1,1)).days
fit=(s['month']['wall_seconds']-s['seven_day']['wall_seconds'])/22;fixed=s['seven_day']['wall_seconds']-7*fit
observations=[]
for name in ('resource-observations','resource-final-observations'):
 x=read(name)
 for sample in x['samples']:
  for r in sample['containers']:
   if r['Name'].endswith('spark-master-1'):
    value,unit=re.match(r'([\d.]+)(\w+)',r['MemUsage']).groups();m=float(value)*({'GiB':1024,'MiB':1,'KiB':1/1024}[unit]);observations.append(dict(at=sample['at'],memory_mib=m,cpu_percent=float(r['CPUPerc'].rstrip('%'))))
storage={k:dict(live_files=sum(r['n'] for r in s[k].values()),live_bytes=sum(r['bytes'] for r in s[k].values()),snapshots=sum(r['snapshots'] for r in s[k].values()),active_manifest_entries=sum(r['manifests'] for r in s[k].values())) for k in ('reference_storage','chunk_storage')}
scale=dict(gate='PASS_BOUNDED_PROCESSING_AND_RECOVERY',seven_day=s['seven_day'],month=s['month'],chunks=[{k:v for k,v in r.items() if k!='pins'} for r in s['completed_chunks']],controlled_interruption=s['controlled_interruption'],recovery_verified=True,completed_chunks_not_reprocessed=True,scientific_equality=s['differences'],operational_metadata_exceptions=s['excluded_operational_metadata'],storage=storage,spark_metrics=event,query_metrics=query,observed_container_max_mib=max(r['memory_mib'] for r in observations),observed_container_max_cpu_percent=max(r['cpu_percent'] for r in observations),memory_scope='Python ru_maxrss measured; configured JVM heap2g, task execution memory and periodic whole-container samples are distinct, no exact JVM/executor RSS peak available',capacity=dict(days=days,source_messages_per_variable=201622,variables=20,fixed_plus_day_fit_seconds=dict(fixed=fixed,per_day=fit),optimistic_same_prefix_month_chunks_hours=(fixed*276+fit*days)/3600,planning_runtime='Approximately1–4 days on this local[1]/2GiB-heap host is a planning envelope, not a demonstrated ETA; native prefix rescanning, history-sized projections, cache/seasonal density, validation and retries can exceed it',live_storage_linear_gib=storage['reference_storage']['live_bytes']*days/29/1024**3,storage_envelope='Allow at least100–250GiB free for sources, Bronze slices, live products, retained snapshots/manifests and retries; unexpired rewrite amplification is not bounded by this one month'),limitations=['All actual20 fields and34 provinces retained; no full23-year backfill executed','GRIB prefix rescanning remains expensive and grows with source position','Large history projection cost and retention growth need remeasurement at broader scales','Spark reference event metrics cover both seven-day and month runs; do not attribute their totals solely to the month','Initial floating reduction drift and final UDF/header normalization failures are retained in original logs; final scientific comparison is exact','Bootstrap recreated the idle Spark container after final comparison, so unexported retry event logs were ephemeral; retained reference event metrics and per-chunk checkpoint timings remain available'])
if (R/'month-replay-final.json').exists():scale['month_replay']=read('month-replay-final')
else:scale['gate']='INCOMPLETE_MONTH_REPLAY_PENDING'
save('historical-scaling',scale)
md('HISTORICAL_SCALING',f'''# Real CAMS historical scaling and recovery

{scale['gate']}. Actual20 original fields,34 provinces, seven days and full leap-February2004; no full-history backfill.

| Measurement | Seven days | February2004 (29 days) |
| --- | ---: | ---: |
| Source-to-publication wall seconds | {s['seven_day']['wall_seconds']:.3f} | {s['month']['wall_seconds']:.3f} |
| Native ingestion seconds | {s['seven_day']['ingest_seconds']:.3f} | {s['month']['ingest_seconds']:.3f} |
| Scientific computation seconds | {s['seven_day']['compute_seconds']:.3f} | {s['month']['compute_seconds']:.3f} |
| Measured Python peak RSS KiB | {s['seven_day']['python_peak_rss_kib']} | {s['month']['python_peak_rss_kib']} |
| GRIB messages selected | 3,600 | 14,160 |
| Cube timestamps including halos | 180 | 708 |
| AQI hourly rows | 5,712 | 23,664 |
| Eligible province-days | 238 | 986 |
| Metric hourly rows | 125,664 | 520,608 |
| Encoded GRIB bytes selected | 7,011,360 | 27,578,016 |
| Logical archive bytes scanned | 376,548,984 | 397,115,640 |

A five-chunk7+7+7+7+1-day plan staged its first completed chunk, began writing the next chunk's Silver and exited75 intentionally. Its current pointer remained empty. Resume verified saved pins, restored staged heads, skipped the completed chunk and retried incomplete work from actual GRIB. Final output equals the independent full calculation across23 products, with zero missing/extra rows and no numeric tolerance. Source time/reference and conversion metadata remain exact. Only four generic grid sample-header clock fields are operational exceptions; slice file IDs are normalized to original archives in lineage, and cube source_file_id/batch_id differ by chunk. Full arrays, message identities, actual clocks and units are compared. All28 final month pins were read through Trino.

Completed chunk wall seconds: {', '.join(f"{r['wall_seconds']:.3f}" for r in s['completed_chunks'])}. Total completed processing {sum(r['wall_seconds'] for r in s['completed_chunks']):.3f}s versus262.073s for the full month. This excludes failed-attempt/startup/revalidation overhead; final successful verification/publication took{s['final_wall_seconds']:.3f}s. Exact all-attempt recovery overhead was not instrumented; intentional incomplete ingest alone rereads approximately one seven-day window. Logs retain failed attempts and fixes, rather than presenting them as an uninterrupted success.

An early comparison found84 rows differing by one floating-point ULP in coverage. Stable point ordering and `math.fsum` fixed it. Ordered physical/wind period reductions also prevent chunk-layout drift. The changed numerical ordering preserves the scientific formula; independent physics, wind, reference and AQI assertions passed. A worker serialization error and generic grid-header sample-clock mismatch were fixed in the acceptance comparison, with final exact content equality. Provider changes during this CAMS run are recorded separately as unexecuted definitions.

Current reference products total{storage['reference_storage']['live_files']} live files/{storage['reference_storage']['live_bytes']:,} bytes/{storage['reference_storage']['snapshots']} snapshots/{storage['reference_storage']['active_manifest_entries']} active manifest entries. Chunked products total{storage['chunk_storage']['live_files']} files/{storage['chunk_storage']['live_bytes']:,} bytes/{storage['chunk_storage']['snapshots']} snapshots/{storage['chunk_storage']['active_manifest_entries']} manifests. These are current data files and retained snapshot counts, not total retained-object storage. Reference Spark task output{event['output_bytes']:,} bytes divided by final live bytes is{event['output_bytes']/storage['reference_storage']['live_bytes']:.2f}×, but includes seven-day and month work plus audit output and is only a bounded write-amplification indicator. Snapshot/file growth remains a backfill concern; no expiration was enabled.

The exported Spark reference event metrics cover both reference scopes: {event['task_count']} tasks, {event['executor_run_ms']/1000:.3f}s executor run time, {event['executor_cpu_ns']/1e9:.3f}s executor CPU, {event['spark_job_wall_ms_sum']/1000:.3f}s summed Spark-job wall time, {event['input_bytes']:,} task-input bytes, {event['output_records']:,} task-output records and {event['max_task_execution_memory_bytes']:,} bytes maximum task execution memory. Those are not exact process RSS peaks. Local[1] uses the driver JVM; the standalone worker executor is unused. Configured JVM heap is2GiB. Periodic whole-container observations reached{scale['observed_container_max_mib']:.1f}MiB and{scale['observed_container_max_cpu_percent']:.2f}% CPU; these samples cover multiple acceptance runs and are not exact per-run peaks. Native ecCodes scan bytes are measured separately from Spark input metrics.

Trino supplied nine measured query observations, {min(r['seconds'] for r in query['samples']):.3f}–{max(r['seconds'] for r in query['samples']):.3f}s after pin reads. Three samples per query establish neither cold-cache behavior nor tail latency. Publication/validation/materialization are included in each scope wall time; their combined residual after ingest and scientific compute is{(s['month']['wall_seconds']-s['month']['ingest_seconds']-s['month']['compute_seconds']):.3f}s for the month, not a separately instrumented validation-only time.

Batching spatial cache writes reduced34 tiny weight files to2 retained active files in the reference run, and cube batching reduced31 files/39 snapshots to7 files/9 snapshots. Approximately512KiB task payload partitioning replaced a170MiB serialized task; later tasks can still exceed1MiB. Projection upserts now avoid unchanged snapshots. Monthly wall time increased relative to the early minimal-lineage run; no overall speedup is claimed. Driver collection is bounded at18,001 cube rows and intervals are limited to31 days. All variables and geography remain present.

The original source inventory has201,622 messages per variable over23 years ({days:,} days; final two hours unavailable). A two-point fixed-plus-day fit gives{fixed:.2f}s fixed +{fit:.2f}s/day; extrapolating276 month chunks with the same early-file scan cost gives only{scale['capacity']['optimistic_same_prefix_month_chunks_hours']:.1f}h. This is optimistic: prefix scans grow to gigabytes for late years, while each chunk currently opens all20 archives. Approximately1–4 days is a planning envelope on this host, with possible overrun from whole-history projection growth, source density, startup, validation and failures. It is not a measured23-year ETA. Linear live storage is about{scale['capacity']['live_storage_linear_gib']:.1f}GiB; plan100–250GiB free including sources, Bronze, retained rewrites and retry allowance, then remeasure. No reliable upper bound on23-year retained metadata/rewrites follows from this month.

Executable: `historical_scaling_integration.py` via the leased acceptance runner (reference → chunks --interrupt-after1 → resume same state); copy each JSON checkpoint to the host before container recreation. Monthly replay has a separate executable `month_replay_integration.py`. See [all metrics, equality and limits](historical-scaling.json), [reference](scaling-deterministic-reference.json), [final recovery](scaling-final-validation.json), [task metrics](scaling-reference-metrics.json), [Trino probes](scaling-query-metrics.json), and [container observations](resource-final-observations.json).
''')
print('Wrote A/B/D acceptance reports')
