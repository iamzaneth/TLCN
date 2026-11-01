# Gold AQI and historical optimization validation

> Current method update: [six-pollutant CAMS v2](SIX_POLLUTANT_AQI.md) passed real one-day Spark/Trino/API validation. All six pollutants participate, while v1 PM-only facts and the strict reference engine remain intact. Production has not been rebuilt by this update.

> Latest update (2026-10-31): the resumed [one-day real Gold pilot](ONE_DAY_GOLD_PILOT.md) **passed** on existing Silver data. It published only to `gold_test_model_aqi_1day/model_aqi_1day`, verified all 20 variables, 816 hourly and 34 daily model AQIs, schemas, pinned Trino reads, projection equality and replay. Production pointers and Silver heads are unchanged. The historical blocked statements below describe the earlier environment; broader dashboard and historical-modernization acceptance remains incomplete.

Date: 2026-10-31. **Partial implementation; end-to-end acceptance is not achieved. No new release has been published.**

## 1. Initial root cause

`aqi/engine.py:eligible` requires `hourly_mean`. The reviewed CAMS hourly contract declares `instantaneous`, including for 60-minute cadence. Reference NULL results are therefore correct. Reference engine and breakpoint files are unchanged. Existing marts join AQI by series/time without method in the join; adding another method there would fan out concentrations. Separate model facts avoid this ambiguity.

The CAMS adapter previously read `[start-11h,end)`. Model interval derivation needs the endpoint at `end`; the new opt-in contract reads that extra timestamp for derivation only. It does not write the extra endpoint into the old concentration fact or alter source temporal metadata. This is an endpoint-read extension, **not proof of the cause of the previously reported 19 missing hours**.

## 2. Actual source completeness and publication audit

Initial Git state contained only untracked `tools/`; it was preserved. No repository AGENTS.md applied. Read existing Gold SQL/schema/runbook, adapters, AQI, publication/timeline, incremental planner, marts, backend history/dashboard/calendar code, frontend calendar/data models, and prior validation evidence.

Docker command failed with permission denied on `/var/run/docker.sock`. Direct localhost Trino access failed with `Operation not permitted`. `live-audit.json` records fresh read-only production/pilot attempts; all are unavailable. The prior report of 34 provinces, six pollutants, 48 expected hours, 29 observed hours and 5,916 valid values **cannot be reconfirmed or attributed to source/Silver/QC/release selection here**. Current release IDs, timeline segment counts, snapshot mappings, file sizes, and exact missing timestamps are unknown. Previous reports remain historical evidence only.

`PYTHONPATH=backend backend/.venv/bin/python scripts/audit_gold_modernization.py` is the reproducible read-only audit. Before publication, compare successful Silver valid timestamps with pinned Gold hours for the exact dataset/release and investigate each omitted hour. Do not fabricate or reprocess upstream data based on this report.

## 3–6. Method, assumptions, and reference preservation

New source contract: `cams-eac4-hourly-model-v1.json`; existing source contracts remain unchanged. Derivation `cams-trapezoidal-hourly-mean-v1` computes `(C_t + C_t+1h)/2` over `[t,t+1h)`. Both endpoints must be present, hourly-aligned, QC-valid, nonnegative finite values in ug/m3 and agree on dataset/version/series/metric/pollutant/vertical/spatial/analysis semantics. No gap filling or interpolation across absent hours occurs.

This assumes linear change; it is an approximation, not measured hourly exposure. For x² over [0,2], the trapezoid gives 2 while the true mean is 4/3, demonstrating unquantified interpolation error. Model/spatial errors are also unquantified.

AQI method `cams-model-aqi-trapezoidal-v1`, profile `cams_model_surface_pm_only_v1`, origin `model_estimated`, label **Model-estimated AQI based on CAMS EAC4**. PM2.5/PM10 at `model_surface` qualify. CO/NO2/SO2/O3 at model level 60 are excluded pending a justified vertical interpretation. No new ozone calculation is enabled; existing reference ozone window tests remain intact.

The model reuses existing NowCast, breakpoint interpolation, PM participation and final decimal half-up rounding. Its private mathematical adapter creates hourly-mean dictionaries only inside the computation boundary; source and estimated facts keep their own temporal types. `vn-aqi-1459-2019-project-v1` and its eligibility are unchanged.

`computable_after_utc` is the interval end, an earliest mathematical bound. It is not an actual ingestion-availability timestamp. Release publication and endpoint availability must also have occurred. Pure calculation with `as_of` suppresses results before the represented interval ends. Historical reanalysis must not be used as an operational forecast or as evidence of real-time historical knowledge.

## 7–9. Hourly/daily results and NULLs

Verified synthetic arithmetic: endpoints 10/30 give 20; correction of middle endpoint 30→50 changes adjacent interval means 20/40→30/50. Constant PM2.5=25 gives hourly NowCast AQI=50 and daily AQI=50. Daily completeness requires 24 estimated intervals and hence 25 endpoint timestamps, with VN local midnight boundaries. Removing the last interval makes the daily result NULL. Leap days and year boundaries are covered.

Missing endpoints, invalid QC/values, incompatible versions and unsupported source methods retain reason codes in the estimated fact. Missing eligible PM makes overall AQI NULL. PM NowCast preserves the 12 fixed chronological slots and two-of-three recent requirement. Daily AQI uses the concentration mean, never the average of hourly AQI. There is no monthly AQI.

Real CAMS hourly/daily valid counts, category distributions and missingness statistics are **unmeasured**. Synthetic results are regression evidence only.

## 10. Additive tables

- `fact_air_quality_hourly_estimated`: release/series/start/metric/derivation grain; estimated value, interval end, status/reason, earliest computability, JSON endpoint semantics/QC/snapshot lineage.
- `fact_model_aqi_hourly`: release/series/hour/method/profile; AQI/status/category, components/provenance JSON.
- `fact_model_aqi_daily`: corresponding VN local daily grain.
- `serve_air_quality_daily`: created by projection builder from daily mart schema plus compatibility ID; partitioned by month of local date rather than release.
- `gold_serving_manifest`: immutable timeline/channel/snapshot mapping/source manifest registry.

Original tables, releases and referenced snapshots remain intact. New model facts are included in release output snapshot mappings and publication validation. Source and reference marts remain separate.

## 11–13. Serving architecture, consistency and incremental semantics

`historical_projection.py` reads the canonical decoded published timeline, skips tombstones, clips every source read to its non-overlapping segment, and reads pinned daily-mart snapshots. It identifies changed months from the symmetric difference of old/new segment identities. Rebuilds replace all daily rows in affected months; unrelated months are retained through Iceberg snapshot evolution. Whole-month reconstruction includes unaffected scopes within that month so corrections/deletions cannot expose superseded rows.

The single Gold writer lock serializes the builder. It checks duplicate logical grains and verifies written month row counts, then appends one registry record pinning the complete serving snapshot and source timeline. Readers never use staging heads. Failure leaves the prior manifest readable; retry restores the previous registered serving snapshot before applying changes. Failed initial staging rows may be replaced only when there is no registered serving manifest. No snapshot expiration occurs. Retention reference inventory now protects snapshots pinned by serving manifests as well as release/timeline snapshots.

Rollback uses exact timeline identity: if no matching projection exists, the canonical fallback is used; no stale projection is substituted. New timelines do not copy every historical row. The refresh job is an explicit CLI; publication-triggered scheduling and live failure/rollback acceptance remain unfinished.

`aqi.model.plan_invalidations` keeps disjoint endpoint corrections separate, expands each through adjacent intervals and PM windows, and rounds to affected VN days. The model build consumes the full 11-hour input halo plus next-day endpoint. Automatic upstream change-inventory orchestration is not wired; callers must rebuild all returned scopes before refreshing projections. The older reference invalidation planner remains unchanged.

## 14. Query optimization and benchmark evidence

For a matching serving manifest, daily/monthly history reads one pinned daily projection instead of per-release snapshot unions. Monthly values still use sum(concentration_sum)/sum(valid_hours), with separate published and calendar expected hours. Monthly summaries currently aggregate the compact daily projection at request time; a physical monthly projection is not implemented.

Daily/monthly projected pagination uses v3 keysets ordered by period/series/pollutant/method/profile, pinning both timeline and serving snapshot. Old OFFSET cursor formats retain their canonical path even if a projection appears later. Canonical scan budgets and response bounds are preserved. Inner historical queries use explicit columns. Dashboard projected requests use one logical scope instead of replaying the whole projection for each legacy segment page.

| Workload | Before, fresh live measurement | After, fresh live measurement |
|---|---|---|
| 24-hour province query | Blocked | Blocked |
| 30-day history | Blocked | Blocked |
| 12-month daily/calendar | Blocked | Blocked |
| Multi-year monthly | Blocked | Blocked |
| All-province annual/monthly comparison | Blocked | Blocked |
| Admin KPIs | Blocked | Blocked |
| Pagination/publication change | Blocked | Blocked |

No production performance improvement or target latency is claimed. Query-contract tests assert one snapshot source and no UNION/OFFSET for the optimized path; these are structural assertions, not storage/latency benchmarks. Existing `scripts/gold_performance_checks.py` and earlier performance reports are retained. Fresh planning/CPU/execution/input bytes/file counts/API latency/render/memory measurements require accessible services and representative history.

## 15–16. API and dashboard changes

Daily/monthly `/api/gold/history` automatically selects a matching projection, otherwise canonical fallback. Corrupt manifests and Trino timeouts remain errors; only a missing additive catalog table permits migration fallback. Missing projection rows do not inherit an older timeline.

New bounded `/api/gold/model-aqi` reads the separate method through canonical release snapshots, exposing origin/method/profile/source/estimated temporal support/status/reason/derivation and provenance. It supports province, timeline, compatibility, time and hourly/daily filters. Its 32-segment diagnostic budget is retained; it does not yet use a model historical projection.

The existing twelve-month calendar has an explicit CAMS model/reference selector, model disclaimer, and method/origin tooltips. Reference remains the UI default. Unpinned calendar responses are no longer cached indefinitely; pinned responses retain bounded timeline-keyed caching. All scientific calculations remain on Gold. No mock fallback was added.

Map overlay with new model facts, default model AQI selection, model admin KPIs, and broader User/Admin trend integration remain unfinished. Existing map/concentration/admin behavior is preserved. No broad redesign was attempted before live data validation.

## 17. Regression evidence

- Gold: **44 passed, 54 subtests passed**.
- Backend excluding seven ASGI tests: **57 passed, 3 skipped, 7 deselected**. Existing tests were retained; deselection is solely in the validation command.
- Frontend: **5 test files passed** with existing node test command.
- Production TypeScript/Vite build: passed.
- Python compilation and `git diff --check`: passed.

Full backend suite was attempted, then interrupted after stalling in TestClient. A bounded standalone reproduction timed out; `asgi-blocker.txt` captures the AnyIO/TestClient portal waiting stack. Root cause is unresolved; this is not counted as a pass or conclusively attributed to the sandbox. Existing FastAPI deprecation warning about httpx is recorded without changing dependencies.

Readable test transcripts accompany this report. New tests cover numerical derivation, strict endpoints, chronology/availability, daily coverage, disjoint corrections, method exclusion, projection month scopes, keysets, old-cursor compatibility, and timeline fallback. Tests also execute the actual model row builder with isolated inputs: 25 endpoints produce 24 interval rows per pollutant, replay preserves output, and deleting one middle endpoint invalidates both adjacent intervals and daily AQI. They do not substitute for Spark/Iceberg/Trino integration or browser tests.

## 18–20. Integration, limitations and remaining work

**Implemented and locally verified:** pure model arithmetic and dependency planning; reference regression tests; projection planning/query contracts; backend repository paths; calendar labeling/cache behavior; frontend build.

**Implemented, not fully validated:** Spark model job and new DDL; materialized projection writes, recovery and atomic publication; model API execution against real tables; correction/deletion/rollback equivalence on real Iceberg snapshots. These must pass isolated-stack acceptance before operational publication.

**Blocked by infrastructure/data access:** current production/pilot audit; missing-hour root-cause investigation; real release publication; all fresh before/after Trino/API measurements; live browser React→FastAPI→Trino→Iceberg validation.

**Deferred or unfinished:** physical monthly/model-calendar projections; automated changed-endpoint refresh orchestration; optimized AQI distribution/admin quality projections; map/default-model/admin integration; browser rendering/memory benchmarks; endpoint ASGI acceptance. Daily projection is the first incremental serving layer; without measured physical layout evidence, compaction, partition evolution and external caches were not added. No full-history or source rebuild was performed.

Acceptance A–E remains **open** until these remaining scientific, operational, API and UI checks are demonstrated with real published data.

## Follow-up one-day pilot attempt

See [ONE_DAY_GOLD_PILOT.md](ONE_DAY_GOLD_PILOT.md) for the bounded real-data
attempt, exact access failures and command ledger. Current Gold regressions:
48 passed plus 54 subtests. The follow-up fixes publication of input halo
observations and enables the dedicated isolated test timeline channel. Real
Spark/Iceberg/Trino acceptance remains blocked; no real release was published.
