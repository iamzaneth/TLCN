# TASK — Final AQ Lakehouse Consolidation, Analytical Completion, Incremental Optimization, and Complete Version-Label Removal

## This is a NEW Codex exec session, but NOT a new implementation

This prompt is the complete operational continuation of the latest task: **Final AQ Lakehouse Consolidation, Analytical Completion, Incremental Optimization, and Complete Version-Label Removal**. Execute its original objective; do NOT reset, restart, redesign or repeat work already completed. Work in the existing `~/Projects/TLCN` working tree. Do not use `resume`, `fork`, a new Git worktree, or checkout of an older commit. Inspect the real state, then continue from it.

The previous agent was interrupted by its usage limit during the SAME TASK. It left extensive **uncommitted** changes. Source code, modified configuration, freshly materialized Iceberg tables and candidate publications must be inspected before taking action. The attached conversation handoff is a partial transcript and can be incomplete; actual files, test logs and catalog state are authoritative.

## Immediate recovery checkpoint from the interrupted session

Known reported progress (VERIFY EVERY ITEM; do not assume final completion):

1. Pre-consolidation working tree had substantial uncommitted dimensional/data/backend changes on top of Git revision `3dc692e`. Initial working tree also contained untracked `spark/jobs/v2/`. No hard reset is authorized.
2. An audit and baseline evidence were written under `docs/architecture/CODEBASE_CONSOLIDATION_PLAN.md` and `reports/consolidation/`.
3. The existing canonical names `silver`/`gold` were occupied by incompatible tables. For a safe isolated cutover the agent chose **`aq_silver` and `aq_gold`**. Preserve those actual validated names rather than mechanically enforcing other names from the original prompt. Code was moved toward `spark/jobs/lakehouse/`.
4. The agent reported all **28 physical tables** copied and reconciled bidirectionally, including schema/type/nullability checks, and a local canonical publication was activated. A reported canonical publication ID is `84f1ed2942fd6466e4d85e5d47143eb4daecb08e56e836d4d303b70c34ffbbc6` (verify current `history` pointer, not a stale ID). The original catalog/publication was intentionally preserved for rollback.
5. Backend dimensional pinned queries against the destination namespace passed 17 historical API probes (HTTP 200), zero dimension orphan checks, full emissions comparison, and 104 series-year direct mean checks. Confirm actual current test logs.
6. Source-aware incremental replacement code was added (`spark/jobs/lakehouse/incremental.py`), with exact deletion of disappeared records and no-change skip behavior. Isolated tests reported correction, withdrawal, empty scope, reinstatement, provider metric disappearance, emissions correction, and replay/full equivalence. Delta processing was SLOWER than full overwrite on a small data sample; do not claim performance improvement without controlled comparisons.
7. Wind derivation was added (`spark/jobs/lakehouse/atmosphere.py`). Local GRIB U10/V10 files reported `uvRelativeToGrid=0`, units `m s**-1` and earth-relative components. Validate vector convention, paired source matching, missing/calm behavior, aggregation and actual derived-fact integration before claiming completeness.
8. WAQI conflicting revisions/supersession processing and a versioned candidate source-availability policy were modified. No unverified correction precedence, missing Ninjas data, or external cloud tombstone can be fabricated. Ninjas remains supported though its API subscription is temporarily unavailable.
9. Exactly two historical DAGs remain required: `landing_batch_to_gold` and `supabase_daily_to_gold`. A prior DAG-plan check was successful; verify live registration, imports, schedule and independent WAQI/Ninjas source readiness after refactoring. NO full historical backfill during this task.
10. Browser tests reportedly passed **57 Playwright** cases. One visual run detected one different pixel on desktop Live; the next visual run reported **zero differences for 10 desktop/mobile pairs**. Preserve both pieces of evidence; do not hide failure or weaken thresholds. Frontend 116 tests and build were re-run at least once. Verify final reports.
11. Python regression counts varied as files/tests were renamed or retired: one mid-run had **1 failure, 350 passes, 18 skips**, later narrower runs showed 237/226 passes and 15/18 skips. These different counts do NOT prove the complete final suite is passing. Identify the precise test inventory, collection errors, accidental test removal, and run the correct full suite again. Preserve required tests and scientific fixtures.
12. The previous agent was in the middle of retiring old writers/readers, moving scientific helper code, normalizing imports, updating docs and implementing targeted Spark integration tests. The latest visible operations included `spark/jobs/lakehouse/tests/publication_integration.py`, source selective updates, source readiness metadata and cleanup of obsolete backend ETL code. The session stopped without a final completion report.
13. Previous local service status: Spark/Nessie/MinIO/Postgres/Airflow available; Trino was restarted and subsequently used. Do not assume services or Airflow locks are still in the same state. Check for active Spark jobs, DAG runs, writer leases and another Codex process before any write/migration.

**First actions:** `git status --short`, `git diff --stat`, inspect `reports/consolidation/` and `docs/architecture/`, inspect `nessie.aq_silver` and `nessie.aq_gold`, inspect canonical publication/current and original rollback publication, check Airflow locks/runs, and inventory all test exits. Identify work already finished, current blockers and safe next steps. If another agent is modifying the same checkout, do not perform concurrent edits/writes. Never reset/discard uncommitted changes.

---

## Original objective and non-negotiable requirements

Deliver ONE canonical production-oriented AQ Lakehouse architecture, **not** multiple V1/V2 generations, while preserving the validated Bronze/Silver/Gold scientific data contracts, ALL original app features and UI, and exactly TWO active historical Airflow DAGs. This is NOT a new clean rebuild. Perform substantial safe implementation rather than stopping at a plan.

### Strict preservation

- Original User, Expert and Admin Dashboard layout, visual styling, maps, chart panels, KPI cards, navigation, filters, detail views, heatmaps, source selection, authorization and responsive behavior must be preserved. Baseline `3dc692e` plus legitimate later fixes. No UI redesign.
- Source support: CAMS EAC4, WAQI Historical CSV, WAQI Live, API Ninjas, Climate TRACE and Vietnam administrative/geographic reference datasets. Keep Ninjas ingestion/series/UI/history support even when its external subscription is temporarily unavailable; do not substitute another API.
- All validated CAMS conversions, geography/spatial weights, temporal semantics and model AQI algorithms remain correct. Daily provider AQI = arithmetic mean of valid selected hourly overall AQI slots (DOUBLE/NULL and coverage preserved); CAMS daily = validated model algorithm; WAQI Historical native daily only when actual overall AQI is present. Monthly/yearly mean = sum eligible daily AQI / number eligible days, never equal-weight monthly means for yearly. Candidate 18/24 policy is NOT automatically approved for production.
- Do not change Git history, reset volumes, delete source archives/operational Supabase, expose unsafe write privileges, or deploy to production. Do not start the full CAMS 2003–2025 backfill during this task.
- Publication must pin a consistent complete set of Silver+Gold table snapshots; all current historical readers must use the selected publication, not mutable table heads. Preserve rollback and retained references.

## A. Complete the code and dependency audit

Identify active modules, required scientific helpers, obsolete code, duplicate repositories, unused API routes, duplicate frontend components, dangling imports, old DDL, old DAGs and docs. Before deletion, prove absence of active dependencies and preserve required scientifically validated functions/tests. Continue/finish `docs/architecture/CODEBASE_CONSOLIDATION_PLAN.md`; do not generate competing plans without need.

## B. Remove obsolete V1/V2 generation labels throughout ACTIVE code and documentation

Consolidate active Spark modules into canonical functional paths (e.g. `spark/jobs/lakehouse/`), active backend repositories into functional names, frontend features into function-named directories, and two DAGs into canonical imports. Keep only the final active physical namespaces verified by the migration (currently **`aq_silver`, `aq_gold`**, not occupied `silver/gold`). Avoid brittle search/replace. Update DDL, S3 locations, Spark table registry, Trino readers, backend configuration, Docker/CI, tests, scripts, Airflow mounts and docs together.

Do not remove legitimate scientific, regulatory, contract, external API or Iceberg format versions such as `method_version`, `policy_version`, `dataset_version`, `standard_version`, GRIB `v10` (northward 10-m wind), source method tags, snapshot IDs, immutable audit hashes or Git evidence. Do not rename the actual meteorological variable `v10` merely because it starts with `v`.

Remove obsolete active generation-specific names (`v1`, `v2`, `legacy`, `gold_dim_v2`, `silver_v2`, etc.) **only when migration and read-path validation are complete**. Audit archives and historical Git commits need not be rewritten; do not corrupt provenance in pursuit of visual naming cleanup. Current canonical documentation must not describe competing active architectures.

## C. Preserve and validate final dimensional Gold

Current expected 8 dimensions: `dim_admin_unit`, `dim_aqi_method`, `dim_boundary`, `dim_date`, `dim_location`, `dim_metric`, `dim_series`, `dim_source`.

Current expected 9 facts: `fact_aqi_hourly`, `fact_aqi_daily`, `fact_aqi_period`, `fact_pollutant_measurement`, `fact_environmental_measurement`, `fact_pollutant_iaqi`, `fact_emission`, `fact_data_quality`, `fact_regulatory_exceedance`.

Internal stage `stg_metric_period` and two publication tables must remain coherent where needed. Do NOT reduce or expand table count for cosmetic reasons. Verify all fact grains, natural/logical keys, dimensional relationships, units, statuses, time windows, partitions, metric identities, no orphan keys, no double counting, null/zero correctness, no IAQI treated as concentration and source method separation. Validate actual populated data, not just empty DDL.

## D. Finish selective incremental Gold materialization

Change impact must be source-aware: affected dataset, series, location, metric, observation UTC hour, Vietnam day, month/year and downstream facts. Implement exact scoped replacement/insertion/update/deletion for corrections, withdrawals, invalidations, old value disappearance, missing-to-valid and valid-to-missing, late arrival, and geographic/method changes. Recompute dependent monthly/yearly sums/counts and other required aggregations; do not rewrite unrelated facts/dimensions. Full and incremental must produce identical business content for the same source inventory, with bidirectional comparisons. Unchanged replay must not change data snapshots unnecessarily. Benchmark both, report cases where incremental is slower. Avoid driver memory explosion and too many small files.

## E. Complete quality, correction and provider unavailability semantics

Explicit policies for missing, zero, duplicate, conflicting observation, eligibility/coverage, source activity and data completeness. WAQI actual timestamp and Ninjas scheduled slot remain distinct. Resolve correction only from verified supersession metadata; otherwise quarantine the ambiguous identity/scope, preserve raw evidence, and continue independent valid identities if contract allows. Missing finalized Ninjas runs from temporary subscription unavailability must not be interpreted as zero or silently block independent valid WAQI publication if source-scoped readiness is correctly validated and documented. Preserve Ninjas source as supported; do not remove or automatically mark permanent deactivation. Cloud moved-time tombstone/withdrawal contracts cannot be claimed complete without real evidence.

## F. Finish pollutant/atmosphere/wind analytics

Cover actual supported CAMS and provider variables including PM1 only when present, PM2.5, PM10, CO, NO2, SO2, O3 and other verified source fields; temperature, humidity, pressure and physical wind components. Correct kg/kg versus kg/m3, µg/m3, mg/m3 and any ppm/ppb conversions only with the required physical inputs, units, temperature, pressure, density and molecular properties. Native unverified provider concentrations/weather must not masquerade as certified standard values. Preserve overall AQI versus pollutant IAQI versus physical concentration.

Complete wind derivation only when paired u/v components are verified to be earth-relative and temporally/spatially aligned; direction is meteorological "from" convention with calm direction unavailable; aggregate vectors before direction. Run integration tests with actual 10u/10v GRIB metadata plus scientific edge-case fixtures; distinguish physically valid model diagnostics from regulatory claims.

## G. Finish emissions and regulatory analytical contracts

Keep Climate TRACE signed emissions/removals, unit status, reporting hierarchy, sector/source identity, and exact canonical content equality (no double counting across aggregate levels). For `fact_regulatory_exceedance` distinguish AQI category, WHO diagnostic, applicable Vietnamese QCVN, unavailable evidence and a genuinely validated concentration exceedance with pollutant, standard/effective version, window, unit, temporal support and coverage. Do not use model estimates as legally certified monitoring or fabricate regulatory conclusions. Restore original Expert/Admin diagnostics and status presentation.

## H. Benchmark Iceberg and Trino safely

Current historical checkpoint had about 1,908 small files / 117.3 MiB current head, but the actual canonical layout must be re-measured. Compare baseline and alternative partition/file-size/compaction layouts in isolated namespaces with identical data/query workloads; measure Spark cost, MERGE rewrite amplification, file count, snapshots, Trino processed bytes, dashboard/API P50/P95, no-change overhead and retained snapshot storage. No production optimization claim without controlled evidence; never expire retained publication references.

## I. Finalize backend/frontend consolidation with full parity

One canonical historical repository/factory and service layer, no active fallback to obsolete generation tables or mock data, all stable external API contracts still served where consumers require. Verify 17 historical endpoints and all role authorization. Keep Supabase Realtime, auth session behavior, Live transports/collectors and source palette. Identify/remove obsolete duplicate UI components and APIs only after consumers/tests have moved. Rerun 116 frontend unit tests, build, 57 browser interactions, desktop/mobile visual comparison across 10 original baseline states; no threshold weakening. Fixture-backed auth/live must not be described as actual cloud integration.

## J. Keep exactly two DAGs, but defer full backfill

Only `landing_batch_to_gold` and `supabase_daily_to_gold` are active historical DAGs, each containing full Bronze→Silver→Gold→validation→publication logic. Preserve 00:30 Asia/Ho_Chi_Minh daily schedule, catchup, source staging, retries, idempotency and serialized publication. No standalone Silver→Gold or extra reconciliation DAG. DAG import/config/plan tests are authorized. Do NOT trigger broad historical runs or full CAMS backfill. Run small targeted isolated tests only if needed to validate changed code and no active writer/DAG lease exists.

## K. Canonical documentation consolidation

Create/complete authoritative current docs under `docs/architecture/`, `docs/data-contracts/`, `docs/operations/`, `docs/validation/` (or compatible repo conventions): system overview, Medallion, Gold ERD/DDL/grains, lineage, publication/rollback, two DAGs, incremental/corrections, AQI, pollutants, atmosphere/wind, emissions, data quality, regulatory exceedance, API/dashboard, tests/performance and backfill runbook. Integrate validated facts from historical docs; retire or move superseded V1/V2/migration reports from the current docs navigation after verifying all important evidence remains. Do not erase primary evidence. All commands and links must match actual canonical paths.

## L. Required completion/testing gates

1. Safe migration: verify all required table copy/content/DDL/nullability, destination Trino readers, 28 coherent snapshots, retained original publication for rollback; no missing referenced snapshots. Resolve active namespace collisions without resetting data.
2. Full/incremental equivalence: insertion, correction, delete/withdrawal, last daily withdrawal, disappearing pollutant metric, emissions correction, replay/no-change, source unavailable, source conflict and independent-source progress. Test both actual data and isolated fixtures.
3. Analytical correctness: annual AQI direct daily comparison (previous 104 series-years), foreign keys, all pollutant units, wind and emissions. Regulatory results only where contract valid.
4. Backend: all original historical API responses, permissions, correct publication-pinned reads.
5. Frontend: 116 tests, build, 57 browser cases, 10 visual pairs at original threshold, preserved User/Expert/Admin routes and UI/UX.
6. Airflow: exactly two active DAGs, correct plans/timezone/readiness and no active conflicting run.
7. Repository cleanup: no stale active module imports/schema paths/DAGs/obsolete docs. Verify that number of collected tests did not shrink merely because tests were moved/deleted; inventory every skipped case. Do NOT equate a narrow test subset with full suite passing.
8. Performance: measured benchmark with actual environment/methodology; report any inconclusive or slower outcome honestly.

## M. Implementation sequence

1. Recover precise current state: Git, live services, catalogs, original/current publications, writer locks, actual tests/logs, unfinished files. First verify if other agents still work on this repo.
2. Fix last incomplete migration, writer/readers, and failing integration/publication tests; keep verified `aq_silver`/`aq_gold` names unless a safer naming decision with evidence exists.
3. Complete and test selective incremental Gold and correction/source availability semantics.
4. Finish physically validated wind, pollutant, atmosphere, emissions and regulatory diagnostics.
5. Safely retire obsolete scientific writers and backend/frontend code, retaining validated algorithms and tests.
6. Consolidate active namespaces/configurations/imports/paths and documentation; maintain a rollback path.
7. Benchmark controlled alternatives and fix actionable bottlenecks.
8. Run complete unit, real-data, API, browser, visual, DAG-plan and publication checks; record exact exits and coverage.
9. Deliver verified result with clear incomplete/blocker statuses, no fake success claims.

## N. Final report and definition of done

Write a final report with: current architecture and full Gold schema inventory; file renames/deletions and verified dependency cleanup; canonical namespace and storage cutover, old/current publication IDs, snapshot/content reconciliations, rollback; two DAGs and scheduling; incremental equivalence/performance; all scientific and regulatory domains with status; original User/Expert/Admin UI/API parity; full regression counts and skips; current docs; remaining blockers (including full CAMS backfill deferred). Use statuses IMPLEMENTED, UNIT TESTED, INTEGRATION VERIFIED, REAL DATA VERIFIED, AIRFLOW VERIFIED, UI PARITY VERIFIED, BLOCKED, INCOMPLETE.

**Do not claim full task completion if contract gates or cleanup remain unresolved. Continue independent safe work until the implementation is coherent. Do not ask for approval for ordinary non-destructive edits/tests. Never execute a destructive reset, old-source deletion, broad backfill or production deployment.**
