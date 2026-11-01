# Airflow Gold readiness and reset defaults — 2026-10-31

**Defaults updated and the complete Silver → Gold DAG passed on one real reporting day through actual DockerOperator tasks. The 601-chunk production reset was NOT triggered.**

## Current default UI Trigger

`silver_cams_to_gold` remains manual and paused. Trigger with empty configuration
resolves to `schema=gold`, `reset_cams=true`, `chunk_days=14`. It discovers the
successful real CAMS dataset from Silver before reset. No hardcoded one-day
scope remains. Current observed source: 201,622 distinct aligned hourly rows,
one grid, all 20 variable mappings, first UTC 2003-01-01 00:00 and last UTC
2025-12-31 21:00. VN date scope is **[2003-01-01,2026-01-02)**, **601 chunks**.
The real installed mapping limit is 1024; the writer pool has one slot.

Reset is CAMS-only, preserving WAQI/Climate TRACE as previously requested. It
removes current CAMS data rows and CAMS publication declarations before rebuilding.
It does not delete Landing/Bronze/Silver, drop the gold namespace, expire snapshots
or remove old physical MinIO files. Native pointers and datasets stay intact.

## Checks before reset

1. Live service/Docker proxy checks.
2. Trino dataset/version, successful rows, grid/time uniqueness and alignment,
   all twenty source variable mappings/units/QC/analysis semantics and schema.
3. Date bounds are derived from actual Silver timestamps. Explicit dates must
   both be present and inside available reporting dates. Empty chunks are
   detected before removing Gold data.
4. Actual Airflow mapping limit and one-slot writer pool are checked before reset.
5. A real DockerOperator Spark preflight verifies Silver snapshot access,
   credentials/S3 reads, source mapping and 34-province geography metadata.
6. Missing Gold tables/additive columns are prepared before reset; incompatible
   field names/types block reset. Every mapped Gold build checks the planned
   immutable CAMS snapshot, refusing a mixed-source rebuild if it changes.

The full range includes partial reporting days at archive edges. Missing outside
endpoints/halo legitimately produce NULL AQI there; this is not filled or hidden.
External host/Silver writers should stay idle during the run.

## Actual schema issue found and repaired

The initial read-only production schema audit found four missing tables:
`fact_air_quality_hourly_estimated`, `fact_model_aqi_hourly`,
`fact_model_aqi_daily`, `gold_serving_manifest`. The new schema preflight safely
created these **empty** structures in gold, without deleting/publishing rows or
changing existing release/timeline pointers.

Six older tables have different physical column order after additive provider
migrations. Names/types match exactly, and Gold writes explicitly select columns
by name. The audit now reports this as compatible order variation, while missing,
extra and mistyped columns still fail; dedicated regression cases cover all three.
Final production preflight: **36 definitions, zero incompatible differences**.
The final successful schema-preparation log is retained; superseded failed/repeated logs have been cleaned up.

## Real DAG acceptance

All three DAGs import in the actual Airflow 2.10.5 container:
`landing_batch_to_gold`, `silver_cams_to_gold`, `supabase_daily_to_gold`.
The Landing DAG also passes the v2 model contract explicitly to its CAMS jobs.
Its upstream tasks and the Supabase provider collection DAG were NOT executed.

Three `DAG.test()` runs used explicit overrides restricting writes to
`gold_test_airflow_ready_20261031_v2` and one real VN day, 2003-01-03. They ran
actual PythonOperators and DockerOperators; no mock source or simulated Spark
success was used. Later runs tested reset against existing test Gold data.
Final run: **manual__2026-10-31T15:45:54.967264+00:00**, state success.

Successful path: service checks → validate/resolve scope → Spark/S3/schema
preflight → choose reset → reset test CAMS → generate commands → mapped Spark
build/publish → daily serving refresh. The keep-current branch was skipped as
expected. Every actual DagRun had a test schema override; none targeted gold.
Final read-only empty-trigger preview checked the installed guards against all
601 production chunks without executing them.

Actual Trino results from the final Airflow-written namespace:

| Output | Rows | Non-NULL |
|---|---:|---:|
| Six pollutant concentrations | 4,896 | 4,896 |
| Fourteen environmental metrics | 11,424 | 11,424 |
| Model V2 hourly AQI | 816 | 816 |
| Model V2 daily AQI | 34 | 34 |

Production current-release mappings, timeline identity and 20,434 CAMS series rows
match the pre-test baseline. Only additive empty schema preparation touched gold
metadata. Existing source values, publication pointers and native data were not
reset. The source cube snapshot remained 5172333380665022782.

## Regression and operational limits

- **25 Airflow config tests pass**: complete empty trigger, leap/calendar edges,
  overrides, source scope validation, invalid parameters and chunk partitioning.
- **63 Gold tests + 58 subtests pass**, including schema compatibility checks.
- Python compilation and `git diff --check` pass.
- Full DAG orchestration passed for one day, including a nonempty isolated reset.
  This is not a promise that every source anomaly, disk/resource shortage or
  external outage over a 601-chunk run can never fail.
- First/last archive days may yield incomplete model AQI by scientific policy.
- The daily serving projection still represents reference concentration marts;
  six-pollutant model AQI is stored separately. No monthly AQI average is created.
- Full production reset/backfill and physical snapshot garbage collection were
  not executed while preparing these defaults.

Retained artifacts: `dag-smoke-schema.txt` (final real DAG run),
`production-schema-prepared.txt`, `trino-smoke-counts.jsonl`,
`production-preservation.jsonl`, and `SUMMARY.json`.
Repeated run logs and temporary default previews were removed after acceptance;
this cleanup does not represent another DAG execution.
