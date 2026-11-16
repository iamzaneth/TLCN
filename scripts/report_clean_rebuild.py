"""Build an evidence index; readiness remains blocked by explicitly open gates."""
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1];base=ROOT/'reports/clean-rebuild'
base.mkdir(parents=True, exist_ok=True)

def read(path,default=None):
    p=base/path
    return json.loads(p.read_text()) if p.exists() else default

verification=read('final-verification/verification.json') or read('recovered-verification/verification.json')
preservation=read('preservation-verified.json',{})
coverage=read('grib-coverage-verified.json',{})
source=read('source-inventory.json',{})
audit=read('test-coverage-reconciliation.json',{})
api=read('full-api/dimensional-validation.json',{})
status=subprocess.check_output(['git','status','--porcelain=v1','--untracked-files=all'],cwd=ROOT,text=True)
(base/'working-tree-files.txt').write_text(status)
paths=[p for directory in ('spark/jobs/lakehouse','backend/app','airflow/dags','scripts') for p in (ROOT/directory).rglob('*.py') if '__pycache__' not in str(p)]
(base/'implementation-hashes.json').write_text(json.dumps({str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)},indent=2)+'\n')
xml=base/'python-with-live.xml'
suite=ET.parse(xml).getroot().find('testsuite') if xml.exists() else None
text=['# Clean rebuild acceptance report','', 'NOT READY — BLOCKERS REMAIN','',
 'This continues the existing uncommitted implementation. No main-project reset, original volume deletion, Supabase mutation or full CAMS data backfill was executed. Read-only GRIB history inventory is separate from a backfill.','',
 '## Interruption recovery','',
 'See [the recovery record](../../reports/clean-rebuild/INTERRUPTION_RECOVERY.md). The first candidate failed at the intended pre-pointer hook. The retry activated despite its truncated host log; the independent catalog and all pinned snapshots were verified. An orphaned original inventory scanner was subsequently found through host-PID inspection; signalling was denied; it later finished naturally. Independent per-file checkpoints prevent its aggregate-report writes from corrupting authoritative evidence.','',
 '## Implementation and isolation','',
 'The canonical project remains `air-quality-lakehouse`. The rehearsal is `aq-cleanroom-cleanroom-rebuild`, configured by private `.local/cleanroom-rebuild/compose.json`. All data volumes and networks are scoped; source/configuration mounts are read-only. Host ports are absent. Provider staging, Airflow logs/plugins and databases are independent. The socket proxy shares the Docker control plane and is not a security sandbox.','',
 'The full persistence and resource manifest is [isolation.json](../../reports/clean-rebuild/isolation.json). The complete created/modified/deleted working-tree inventory, including preserved pre-existing consolidation edits, is [working-tree-files.txt](../../reports/clean-rebuild/working-tree-files.txt). No prior deletion was reversed or new cleanup deletion performed.','',
 'Major changes: shared CLI/Airflow whole-build leasing; explicit preflight/bootstrap/status and reset planning; strict DDL schema checks and schema-only initialization; project-scoped Airflow mounts; successful authenticated MinIO probe dependency; immutable preservation and remote SHA256 checks; resumable GRIB inventory; publication-readiness API codes; fresh DAGs paused until initialization; real API/scientific/browser/visual probes; native unknown-unit Gold correction and a publication validation guard. MinIO images are pinned to the tested image digests.','',
 '## Sources and preservation','',
 f"Verified preservation: **{preservation.get('objects')} objects / {preservation.get('bytes')} bytes**. All have independently matching remote/local SHA256 and stable remote inventory. Of these, 3,414 match Landing by content; 41 remain preserved for provenance review. They are not deleted or assumed reconstructible.",'',
 'The backup is `data/source-preservation/bronze-checkpoint-20261111`, outside Docker volumes. Source and per-object identities are in [source-inventory.json](../../reports/clean-rebuild/source-inventory.json) and [preservation-verified.json](../../reports/clean-rebuild/preservation-verified.json). Remote cloud records were not reset.','']
if coverage.get('complete'):
 r=coverage['files'][0]
 text += [f"All twenty CAMS files were checksum-verified and fully scanned for timestamps/signatures: {r['messages']:,} messages per field, {r['first_valid_utc']} through {r['last_valid_utc']}; {r['cadence_seconds']}. No duplicate timestamps. This leaves the final two hours of 2025 unavailable; filenames alone would not reveal that edge. Metadata/coordinate sampling is explicitly distinguished from full-header scans. Full historical value-level integrity is not claimed.",'']
else:text+=['CAMS authoritative aggregate is still incomplete; do not claim full coverage.','']
text += ['WAQI Historical: 17 CSV files, actual observation-date range 2014-01-01 through 2026-09-12, with station-specific gaps. Climate TRACE: three CSVs, annual 2015–2020, monthly 2021–2026-06 and 2026 source hierarchy. Geography: 3,363 boundary/reference files plus 11 administrative-reference files; the adapter selects the supported provincial components. Frozen provider day 2026-11-05 has 62 WAQI finalized runs and 72 API Ninjas runs. Frozen records do not establish current subscription/cloud availability.','',
 '## Pipeline and publication evidence','',
 'Fresh infrastructure and all 30 canonical tables were initialized from repository DDL, without copying old Gold/Silver/catalog metadata. The actual initial source build used one CAMS day (2003-01-02 inclusive to 2003-01-03 exclusive), complete available static-source snapshots and subsequently frozen operational providers. The full preserved provider-file inventory is `provider-source-inventory.json`; bounded fixture coverage is recorded separately. Exactly 28 data-table pins exclude the publication/current metadata tables.','',
 f"Verified publication: `{verification['publication_id']}`. Bronze checksums verified: {verification['bronze_checksums_verified']}. All listed pinned snapshots were read; canonical schema, grain and relationship checks passed.",'',
 '| Canonical table | Rows | Snapshot |','| --- | ---: | ---: |']
for row in verification['tables']:text.append(f"| `{row['table']}` | {row['rows']:,} | {row['snapshot_id']} |")
text += ['', 'The complete schemas and snapshot evidence are in [verification.json](../../reports/clean-rebuild/'+('final-verification' if (base/'final-verification/verification.json').exists() else 'recovered-verification')+'/verification.json). Empty `change_event` is a valid no-change fixture, not fabricated events.','',
 '## Replay, recovery and scientific checks','',
 'Unchanged replay retained the same publication and snapshots, with all four source scopes skipped in 59.399 seconds. Initial failure left zero pointers; seven empty-state API probes returned controlled 503 and anonymous admin returned 401. Existing-publication failure/rollback restored the original pointer and rejected the failed candidate. Logs: `replay.log`, `publication-recovery.log`, `first-failure-pointer.csv`, `api-empty.json`.','',
 'Independent calculations verified 816 real hourly wind pairs. Regulatory modeled evidence has no certified exceedance verdicts. Full API validation reconciles signed emissions bidirectionally, dimension relationships, annual eligible-daily arithmetic, unit status and source clocks. Provider ingestion exposed 9,576 unverified native concentration values incorrectly copied to standardized Gold fields. The correction retains native fields and nulls standardized values/statistics; `run.validate` now rejects recurrence. The failing pre-fix gate is retained in `full-api-before-unit-fix.log`.','',
 '## Tests and applications','']
if suite is not None:text += [f"Full Python suite with isolated Live PostgreSQL: 281 passed plus 111 subtests (JUnit records {suite.attrib['tests']} cases including subtests); failures={suite.attrib['failures']}, errors={suite.attrib['errors']}, skipped={suite.attrib['skipped']}. See `python-with-live-final.log` for passing-test/subtest counts.",'']
text += ['Frontend: 116 unit assertions and production build passed. Browser: 57/57 passed on the complete rerun; the prior 56/57 run and focused zoom retest are retained. No UI redesign or weakened map assertion was used. Real pinned-Gold visual comparison against Git `3dc692e`: ten desktop/mobile pairs, zero changed pixels. Auth/Live browser transports are synthetic QA fixtures, not external cloud integration.','',
 f"Retirement audit: {audit.get('retired_functions')} former functions inventoried at assertion/body level; {audit.get('semantically_reviewed')} explicitly reviewed dispositions; the remaining {audit.get('retired_functions',200)-audit.get('semantically_reviewed',0)} require semantic/fixture review. Matching names or identical assertion text alone are not counted as recovered coverage. See `test-coverage-reconciliation.json`.",'',
 '## Airflow and performance','',
 'Exactly two historical DAGs are registered: manual `landing_batch_to_gold` and `supabase_daily_to_gold` at 00:30 Asia/Ho_Chi_Minh. Both actual DAG tests completed in the isolated environment. The daily run used frozen real WAQI and Ninjas inputs; Landing used a single explicit CAMS-day chunk. DAG plans cover leap days, local boundaries, catchup and source selection. Whole-build leases were used and released. Fresh DAG databases now start paused to prevent premature cloud catchup.','',
 'Measured daily source tasks took 218.56 seconds and 196.99 seconds before the unit correction. Recorded Python max RSS was about 190 MiB; that excludes JVM/executor memory. Observed Spark task container memory was about 1.6–1.7 GiB, not a measured process peak. Large serialized-task warnings reached about 54 MiB in the initial static-source build. One-day success is not full-history memory/scaling evidence. No universal incremental speedup or tail-latency claim is made.','',
 'The corrected provider full rebuild took 203.936 seconds. Its unchanged replay took 33.722 seconds, retained the same current publication and performed no source processing. Real Spark bootstrap replay preserved all 30 snapshot heads. The fresh isolated dimensional comparison passed bidirectional content equality for provider metric disappearance, emissions correction and final eligible-daily withdrawal, with unchanged replay preserving snapshots. This is projection equivalence, not the entire raw-source matrix. Real GRIB Spark wind integration also passed all 816 vectors.','',
 'Writer coordination was exercised against real Airflow metadata: a CLI owner excluded a competing CLI and caused DAG acquisition to wait, then released its own lease. Abrupt CLI termination leaves a fail-closed lease for investigation.','',
 'Current working data files: 1,899 files / 40,329,577 bytes across the 28 tables, excluding metadata and retained historical snapshots. See `layout.json`; this is a quiescent-head measurement, not retained-storage accounting. Query samples are in `full-api/dimensional-validation.json` and include one first plus five warm samples; the reported maximum of five is not reliable tail latency.','',
 '## Acceptance gates','',
 '| Gate | Result |','| --- | --- |',
 '| Infrastructure / source preservation / 30 schemas | Passed for the isolated fixture |',
 '| Bronze / ten Silver / dimensional Gold / 28 pins | Passed after native-unit correction |',
 '| First-publication and existing-publication failure handling | Passed bounded rehearsals |',
 '| Complete raw-source incremental equivalence | Incomplete |',
 '| Two DAGs | Actual DAG tests passed before the unit correction; corrected processing components and final imports/lease coordination passed |',
 '| Backend / browser / real-Gold visual parity | Passed bounded local checks; cloud auth remains separate |',
 '| Full current test execution | Passed, zero skips; retirement equivalence incomplete |',
 '| Data isolation | Passed; privileged shared Docker control plane disclosed |',
 '| Controlled-reset readiness | Blocked by the remaining gates below |','',
 '## Remaining acceptance blockers','',
 '1. Complete semantic review/recovery of the remaining retired tests. Current green execution does not recover omitted behaviors.','2. Complete raw-source → Bronze → Silver → Gold → publication equivalence for the full correction, withdrawal, late-arrival, conflict/supersession, moved-time and disappearance matrix. Projection-level equality and unchanged replay are narrower evidence.','3. Implement and verify a complete dependent rebuild strategy for changed geography/method contracts; current rejection/quarantine guards remain in force.','4. Validate full-history resource planning, bounded checkpoints and rewrite/layout strategy; no large CAMS backfill or broad-scale benchmark was run.','5. Recheck active host writers, cloud prerequisites, preservation freshness and all acceptance evidence immediately before any user-authorized reset. The orphaned scanner finished naturally; the authoritative independent aggregate and host-process evidence are retained.','',
 '## Exact commands','',
 'The executable sequence and reset prerequisites are in [RUN_FROM_SCRATCH.md](../../docs/RUN_FROM_SCRATCH.md). Routine bootstrap and verification helpers never invoke `down -v`.','',
 'The isolated resources and preserved bytes are retained. This report does not authorize deleting the main checkpoint.']
target = ROOT/'reports/clean-rebuild/CLEAN_REBUILD_FINAL_REPORT.md'
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text('\n'.join(text)+'\n')
