# One-day Gold pilot — real-data acceptance, 2026-10-31

> Hồ sơ theo thời điểm nghiệm thu. Log/ảnh và kết quả trung gian đã được dọn; các kết quả dưới đây không phải một lần kiểm tra mới. Xem [chính sách lưu bằng chứng](../../README.md).

> New method update: the [six-pollutant v2 pilot](SIX_POLLUTANT_AQI.md) also passed on the same real reporting day. This document below preserves the original PM-only v1 acceptance results.

**PASSED on real Silver data for 2003-01-03, Asia/Ho_Chi_Minh. Ready to proceed to a separately scoped seven-day validation. No seven-day run or historical backfill was started.**

This report supersedes the earlier blocked attempt (`ONE_DAY_GOLD_PILOT_BLOCKED.md`, bản tạm đã dọn). Docker and local service access were restored through approved execution outside the sandbox. Only isolated Gold tables and their test publication channel were written. Landing, Bronze and Silver were not reprocessed. Production publication pointers and all eight Silver input heads remained unchanged.

## 1. Test environment

- Spark **3.5.4**, confirmed by live Spark logs; Iceberg **1.7.1** runtime JAR loaded by the actual job.
- Trino **476**, live `/v1/info` HTTP 200, coordinator started and available.
- MinIO live health HTTP 200. Successful real Iceberg reads/writes also exercised MinIO.
- Nessie `/api/v2/config` HTTP 200, actual API v2, default branch `main`; configured service image 0.104.5. Successful isolated catalog commits exercised Nessie.
- Namespace: **gold_test_model_aqi_1day**. Channel: **model_aqi_1day**.
- Execution: existing `run.py`, `--master local[1] --driver-memory 2g`, UTC Spark session, existing real `silver` namespace. The standalone worker service was healthy; this job deliberately executed in local mode.
- Before starting, the Spark container's `/tmp/tlcn-gold-writer.lock` was successfully acquired and released and no other Gold submit process was found. Actual build/replay held the existing single-writer lock.
- Physical schema audit: **36 executable DDL table definitions, zero differences**. The serving builder subsequently created its additional CTAS daily projection. No production migration was applied.

Evidence: service inventory (`one_day_live/services.txt`, bản tạm đã dọn), [Spark build](one_day_live/spark-build-1.txt), schema audit (`one_day_live/schema-audit.txt`, bản tạm đã dọn), [commands and exit codes](one_day_live/commands.json).

## 2. Real input data and reporting boundaries

- Vietnamese reporting date: **2003-01-03**.
- Published UTC interval: **[2003-01-02T17:00:00+00:00, 2003-01-03T17:00:00+00:00)**.
- Input halo starts **2003-01-02T06:00:00+00:00**; the endpoint at **2003-01-03T17:00:00+00:00** is included for derivation.
- **36 consecutive hourly timestamps**, one compatible regular grid, all 20 variables present and valid at all 575 cells. This supplies 35 estimated input intervals: 11 preceding NowCast intervals plus 24 reporting intervals.
- Real dataset ID: `5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f`; registry version **EAC4-hourly-v1**. Validation datasets were excluded.
- Gold source contract **cams-eac4-hourly-model-v1**; source metadata remains **instantaneous**, cadence 60 minutes. All twenty variable registry records are QC `validated`, instantaneous, analysis (`dataType=an`). The actual ingestion attempt is recorded for every timestamp in selection.json.
- Grid: 25 × 23 = 575 points, 0.75-degree regular lon/lat, EPSG:4326; grid identity/coordinates came from pinned Silver tables.

Input snapshots actually used by the Spark release:

| Silver table | Snapshot ID |
|---|---:|
| dataset | 4178771060506678062 |
| cams_cube_standard | 5172333380665022782 |
| cams_cube_standard_source | 8078056174898903242 |
| cams_grid | 1059032710422897454 |
| cams_grid_point | 249329265874789882 |
| ingestion_run | 7855398175343449892 |
| admin_unit | 6072349120931029302 |
| admin_boundary | 2881525427966311540 |

The release input manifest exactly matches these eight pinned snapshots; all heads were rechecked unchanged after execution. Full timestamps, source unit/QC/conversion registry and dataset metadata are in [selection.json](one_day_live/selection.json). No raw GRIB download, upstream normalization or source modification occurred.

## 3. Gold concentration results

Six pollutants each produced **816 valid / 0 NULL** instantaneous province-hour values: PM2.5, PM10, CO, NO2, SO2 and O3. Total **4,896**. All 34 reporting provinces are present, with exactly 24 source hours per pollutant and no duplicate keys or halo facts in the output scope.

All six use standardized `ug/m3` directly from Silver. PM2.5/PM10 retain `model_surface`; gases retain `model_level_60`. Source cadence, temporal support, unit, vertical support, per-row input snapshot and QC were checked for every output. No additional concentration conversion was applied.

Independent Python `math.fsum` reconstructed every province value from the pinned Silver grid arrays and published intersection weights. All **16,320 twenty-variable province-hour values** matched. Independent geometric intersection checks also rebuilt representative weight fractions from actual Silver boundaries/grid coordinates, using a direct spherical CEA shoelace area integral rather than Gold's area function:

| Province code | Intersecting cells | Maximum area-fraction difference |
|---|---:|---:|
| 01 | 4 | 2.63e-12 |
| 48 | 13 | 1.49e-12 |
| 56 | 45 | 2.01e-12 |

Codes 48/56 include exactly the declared Hoàng Sa/Trường Sa child geometries, using union so islands are not counted twice. All 34 provinces were checked numerically; geometric area fractions were independently reconstructed for these three representative provinces. Coverage differs from 1 only at tiny floating-point geometry roundoff; the declared 0.95 coverage gate passed.

## 4. All fourteen environmental metrics

Each environmental metric produced **816 valid / 0 NULL** values, totaling **11,424**. Together with the concentration branch: **16,320** real hourly values.

| Silver column | Standardized unit | Required input coverage | Gold valid / NULL |
|---|---|---|---:|
| aod550 | 1 | 36 × 575 valid cells | 816 / 0 |
| co_column | mg/m2 | 36 × 575 valid cells | 816 / 0 |
| d2m | degC | 36 × 575 valid cells | 816 / 0 |
| no2_column | mg/m2 | 36 × 575 valid cells | 816 / 0 |
| pm1 | ug/m3 | 36 × 575 valid cells | 816 / 0 |
| so2_column | mg/m2 | 36 × 575 valid cells | 816 / 0 |
| t2m | degC | 36 × 575 valid cells | 816 / 0 |
| no2 | ug/m3 | 36 × 575 valid cells | 816 / 0 |
| o3 | ug/m3 | 36 × 575 valid cells | 816 / 0 |
| pm2p5 | ug/m3 | 36 × 575 valid cells | 816 / 0 |
| q_model | kg/kg | 36 × 575 valid cells | 816 / 0 |
| v10 | m/s | 36 × 575 valid cells | 816 / 0 |
| co | ug/m3 | 36 × 575 valid cells | 816 / 0 |
| so2 | ug/m3 | 36 × 575 valid cells | 816 / 0 |
| u10 | m/s | 36 × 575 valid cells | 816 / 0 |
| mslp | hPa | 36 × 575 valid cells | 816 / 0 |
| o3_column | mg/m2 | 36 × 575 valid cells | 816 / 0 |
| pm10 | ug/m3 | 36 × 575 valid cells | 816 / 0 |
| sp | hPa | 36 × 575 valid cells | 816 / 0 |
| t_model | degC | 36 × 575 valid cells | 816 / 0 |

The table lists all twenty actual variables so the six/14 split is inspectable. The environmental branch consists of pm1, aod550, four `_column` masses, t2m, d2m, t_model, sp, mslp, u10, v10 and q_model.

Column mass remains an areal density (`mg/m2`), never a volume concentration. AOD is dimensionless. Temperatures and signed wind components retain signed values; winds are averaged as components, never directions. Model temperature/humidity retain level 60; near-surface temperatures retain 2 m, winds 10 m, and columns/AOD atmospheric-column support. Every output's vertical/unit/QC/temporal support was asserted against these policies.

The spatial statistic is an intensive area mean. Daily temporal statistics use available native instantaneous samples. There are no accumulated fields or extensive totals requiring summation in this selected registry. Environmental metrics never participate in AQI.

Daily and one-day-scoped monthly environmental marts each have **476 rows** (34 × 14), all with 24 valid samples and zero missing slots. Sum, mean, min and max for every row were independently recomputed from reconstructed hourly values. `valid_samples` is persisted; expected=24 and missing=0 are derived for this one-day hourly contract, rather than falsely claiming separate stored expected/missing columns.

## 5. Trapezoidal interval means

Method **cams-trapezoidal-hourly-mean-v1** computes `(C_t + C_t+1h)/2` for **[t,t+1h)**. Both endpoints and snapshot lineage were checked. All **4,896** six-pollutant estimated interval rows are eligible; the PM2.5/PM10 subset has the theoretical **1,632** rows. The four gas estimates do not grant gas eligibility for AQI.

Every interval start/end, last-day endpoint, earliest computability (`interval_end_utc`), derivation/status and input snapshot list was verified independently. All values matched, including first and last reporting intervals. No preceding halo interval or next-day source endpoint appears as an extra reporting observation.

Representative PM2.5 values, in ug/m3:

| Province | Interval start UTC | C_t | C_t+1h | Estimated interval mean |
|---|---|---:|---:|---:|
| 56 | 2003-01-02T17:00:00+00:00 | 20.615390579 | 21.162540575 | 20.888965577 |
| 56 | 2003-01-03T16:00:00+00:00 | 18.090811160 | 18.258874067 | 18.174842614 |
| 48 | 2003-01-02T17:00:00+00:00 | 29.686856340 | 29.598989427 | 29.642922884 |
| 48 | 2003-01-03T16:00:00+00:00 | 20.350674582 | 19.062726442 | 19.706700512 |
| 01 | 2003-01-02T17:00:00+00:00 | 90.924339179 | 88.437999148 | 89.681169164 |
| 01 | 2003-01-03T16:00:00+00:00 | 514.649358035 | 527.693263201 | 521.171310618 |

The approximation assumes linear variation between endpoints. It is not a measured hourly mean or an authoritative model-provided hourly mean. `computable_after_utc` is the earliest mathematical bound, not proof of operational ingestion availability. Source facts remain instantaneous.

## 6. Hourly and daily model-estimated AQI

**Model-estimated AQI based on CAMS EAC4**. Method **cams-model-aqi-trapezoidal-v1**; profile **cams_model_surface_pm_only_v1**; origin `model_estimated`.

- Hourly: **816 valid / 0 NULL**, one per series/hour, all 34 provinces × 24 hours.
- Daily: **34 valid / 0 NULL**, one per series/local date.
- Every hourly PM component uses all **12 chronological estimated intervals**, including the first reporting hour. Every daily PM component uses all **24 estimated intervals**.
- An independent oracle (no imports from the project's AQI/derivation engines) recalculated all PM NowCasts, weights, breakpoint interpolation, half-up rounding, overall maxima, dominant pollutants, category and color.
- Every daily result was recomputed from the 24 estimated concentration mean, never an average of hourly AQI. Gas level-60 fields remain excluded.

Independent raw PM sub-index examples and resulting AQI:

| Province | Period | Time / VN local day | PM2.5 raw index | PM10 raw index | Overall AQI |
|---|---|---|---:|---:|---:|
| 01 | hourly | 2003-01-02T17:00:00.000Z | 164.675254376 | 95.946378392 | 165 |
| 01 | hourly | 2003-01-03T16:00:00.000Z | 494.730798810 | 500.000000000 | 500 |
| 48 | hourly | 2003-01-02T17:00:00.000Z | 58.096574321 | 42.213975325 | 58 |
| 48 | hourly | 2003-01-03T16:00:00.000Z | 39.989354554 | 29.139855560 | 40 |
| 56 | hourly | 2003-01-02T17:00:00.000Z | 39.983516455 | 30.189901476 | 40 |
| 56 | hourly | 2003-01-03T16:00:00.000Z | 34.297175704 | 27.135794021 | 34 |
| 01 | daily | 2003-01-03 | 216.218495303 | 142.269142500 | 216 |
| 48 | daily | 2003-01-03 | 37.309900129 | 27.544011153 | 37 |
| 56 | daily | 2003-01-03 | 36.767293346 | 29.125775312 | 37 |

AQI category counts, counted once per overall slot:

| Category | Hourly slots | Daily provinces |
|---|---:|---:|
| good | 291 | 10 |
| moderate | 282 | 11 |
| poor | 149 | 6 |
| unhealthy | 62 | 6 |
| very_unhealthy | 22 | 1 |
| hazardous | 10 | 0 |

No national AQI average or monthly averaged AQI was created. Terminal AQI=500 values follow the preserved breakpoint-domain cap; they were independently checked.

Across **27,540** floating comparisons (values, estimates, component indices and mart statistics), maximum absolute error was **5.821e-11**, maximum scaled error **1.756e-15**. Acceptance used relative tolerance 2e-10 and absolute tolerance 1e-9. Category, rounded AQI, status, timestamps and lineage comparisons were exact.

## 7. Reference VN_AQI preservation

Reference facts remain **vn-aqi-1459-2019-project-v1**, with **816 hourly NULLs and 34 daily NULLs** for instantaneous CAMS inputs. This is the correct reference eligibility outcome. Model estimates are in separate tables and profile/method identities, preventing mart fan-out or substitution.

The reference engine and breakpoint files were byte-compared with Git HEAD and have identical SHA256 hashes: [reference-preservation.json](one_day_live/reference-preservation.json). No source temporal metadata, official breakpoint or reference rule was weakened. Model AQI numbers are explicitly labeled as estimates.

## 8. Publication, actual Trino reads, marts and replay

Test release:

`89b7c5dd86042eef34ceadaf13e6a2ef7f9127b1c4d7d48279354830d54f5d49`

Test timeline:

`818e6ef284d2791884d5bbb46fc0f450f5be1c2dca74ecbb9b08089359255261`

Source contract SHA256: `7edbbada7c65903d466ec60e2e20bbfedf1392699c3652a8268ae0210d9ed3b1`. Gold code SHA256: `45ad4b5a0f1128ebd1fae62c12f50a4bc27d39fd358cb02494f4addd3062c348`. The immutable release registry, current test pointer and single timeline segment all agree on scope, release and output snapshots.

| Output | Verified count |
|---|---:|
| Concentration hourly facts | 4,896 |
| Environmental hourly facts | 11,424 |
| Estimated hourly intervals, all six / PM subset | 4,896 / 1,632 |
| Model AQI hourly / daily | 816 / 34 |
| Reference AQI hourly / daily, all NULL | 816 / 34 |
| Hourly concentration mart | 4,896 |
| Daily / monthly concentration mart | 204 / 204 |
| Environmental daily / monthly mart | 476 / 476 |
| Source quality daily mart | 204 |
| Canonical daily serving projection | 204 |

Daily concentration sum/mean/min/max, valid/expected/missing counts were independently checked. Source quality has 24 observed and valid slots, zero invalid/missing slots per metric/series/day. Monthly concentration rows contain this one published day: 24 valid hours, **744 calendar expected hours**, one valid day and zero reference-AQI days. No monthly AQI exists. The monthly values/sums equal the correctly weighted one-day sufficient statistics.

The actual daily serving projection exactly equals the canonical daily mart, all 204 full records, and pins the same timeline. Serving snapshot: **6696705487351496423**. **It serves reference concentration marts, not model AQI**; the separate 34 model daily facts are validated independently. AQI is never counted six times because six concentration mart rows share it.

The identical Spark command was replayed successfully. It returned `GOLD_REPLAY` with the same release and snapshot mapping, left one release and one timeline registry entry, and did not duplicate facts. Every output table head was separately checked against its registered pinned snapshot after replay. Failure injection/withdrawal/rollback were not exercised in this one-day acceptance and remain later operational tests.

Published snapshot mapping, verified by actual Trino time-travel queries:

| Output table | Snapshot ID |
|---|---:|
| bridge_cams_region_weight | 5028243905363465372 |
| bridge_source_variable_metric | 6721837908107668961 |
| dim_admin_unit | 4222321700983089627 |
| dim_air_quality_series | 620296321038898683 |
| dim_aqi_method | 3611841039753588593 |
| dim_date | 3783849533679545772 |
| dim_geo_component | 2649359131439197455 |
| dim_hour | 815208436647852076 |
| dim_location | 1406778326709888160 |
| dim_metric | 8307216046959143880 |
| fact_air_quality_hourly | 2430592793257746054 |
| fact_air_quality_hourly_estimated | 8206709970294016359 |
| fact_aqi_daily | 784242777854346009 |
| fact_aqi_hourly | 6307906261199142261 |
| fact_aqi_pollutant_daily | 4948825589911569420 |
| fact_aqi_pollutant_hourly | 857446377902372585 |
| fact_environmental_hourly | 5646372254808732871 |
| fact_model_aqi_daily | 2319679747599699087 |
| fact_model_aqi_hourly | 3838536707559027284 |
| mart_air_quality_daily | 206814876537506163 |
| mart_air_quality_hourly | 7895776651849511781 |
| mart_air_quality_monthly | 5649496400391079862 |
| mart_environmental_daily | 3991740000001795688 |
| mart_environmental_monthly | 473593433001646097 |
| mart_source_quality_daily | 8633568753265404980 |
| ref_aqi_breakpoint | 7743703851259491154 |
| serve_air_quality_daily | 6696705487351496423 |

`fact_measurement_provenance` remains empty for this CAMS adapter; lineage is carried by source dataset/series metadata, per-row input snapshot/run IDs, model lineage JSON and the full release input/contract manifest. No nonexistent sidecar rows are claimed.

Both production `gold_current_release` channels (air_quality/native_sources) and `gold_timeline_current` were compared before/after with exact identity/mapping equality. All eight Silver table heads were unchanged. Global Nessie catalog commits advanced for isolated Gold writes as expected; this does not mean a Silver table changed.

## 9. Execution metrics, commands and corrected validation assumptions

Initial real Spark build: **43.673 seconds**. Driver collected **7,344** bounded concentration endpoint rows (36 × 34 × 6) in one collect call; only 4,896 concentration rows were published.

| Phase | Seconds |
|---|---:|
| foundation_seconds | 4.878 |
| spatial_seconds | 8.439 |
| adapter_seconds | 19.115 |
| aqi_seconds | 4.642 |
| marts_seconds | 2.297 |
| validation_seconds | 3.134 |
| publish_seconds | 1.467 |

Adapter timing includes spatial work; the timing rows must not be summed as independent phases. The job used one local execution thread and a 2 GiB driver; Spark reported about 1,048.8 MiB block-manager memory. Container resources (`one_day_live/container-resources.txt`, bản tạm đã dọn) records an after-run development-host sample with a 14.84 GiB container memory limit. It is not peak job RSS. Peak Spark memory and full process CPU were not instrumented and are not invented.

Actual bounded Trino reads (latest recorded executions, milliseconds except bytes):

| Query | Client elapsed ms | Planning ms | CPU ms | Execution wall ms | Physical bytes |
|---|---:|---:|---:|---:|---:|
| read_fact_air_quality_hourly | 58.4 | 6 | 8 | 8 | 48,442 |
| read_fact_environmental_hourly | 93.4 | 3 | 4 | 4 | 105,520 |
| read_fact_air_quality_hourly_estimated | 84.6 | 3 | 5 | 5 | 189,745 |
| read_fact_model_aqi_hourly | 33.1 | 5 | 2 | 2 | 85,146 |
| read_fact_model_aqi_daily | 20.6 | 3 | 1 | 1 | 14,972 |
| serving_rows | 25.4 | 3 | 2 | 2 | 22,473 |

These are repeated one-day validation reads on a local development stack, not cold-cache or production-scale benchmarks. Query planning/execution/splits/bytes/peak-memory statistics and exact SQL are in [trino-evidence.json](one_day_live/trino-evidence.json).

| Fact | Head files | Bytes | Records |
|---|---:|---:|---:|
| fact_air_quality_hourly | 1 | 48,442 | 4,896 |
| fact_environmental_hourly | 2 | 105,520 | 11,424 |
| fact_air_quality_hourly_estimated | 1 | 189,745 | 4,896 |
| fact_model_aqi_hourly | 1 | 85,146 | 816 |
| fact_model_aqi_daily | 1 | 14,972 | 34 |

The scope lies within one UTC month but spans two UTC dates. Environmental partitioning `(release_id, days(hour_start_utc))` therefore writes two files for one Vietnamese reporting day. No compaction, snapshot expiration or partition evolution was performed. Source archive metadata was inspected to select a day; only its one-day/halo values were processed into Gold.

Corrections during validation:

1. The initial independent query transported Iceberg REAL arrays as short JSON decimal literals, causing a spurious ~4e-6 comparison difference. Casting Silver arrays to ARRAY(DOUBLE) before transport preserved the exact stored binary values. Tolerances were not relaxed and source data was not changed.
2. The first independent geometric oracle included all commune children of a province. The declared reporting policy includes the province and only the two explicit archipelago children. Restricting the oracle to that policy resolved the discrepancy; Gold's declared geography was correct.
3. Initial discovery-script indentation and one Docker stats CLI usage error were fixed and rerun. These are recorded as failed commands rather than concealed.

No Gold transformation defect required a code change during this resumed execution. The preceding session's halo-scope/test-channel fixes were exercised on real data. No unrelated API/dashboard work was performed.

Regressions: **48 Gold tests passed, 54 subtests passed**. Python compilation and `git diff --check` pass. These local results supplement, and do not replace, the real Spark/Iceberg/Trino checks above.

## 10. Final acceptance

| Component | Classification |
|---|---|
| Existing real Silver and adequate one-day/halo coverage | Passed on real data |
| All twenty variables, units/QC/temporal/vertical support | Passed on real data |
| All province-hour values and representative geographic weights | Passed on real data |
| Trapezoidal intervals, first/last boundaries and lineage | Passed on real data |
| Hourly/daily PM-only model AQI, completeness, categories/dominance | Passed on real data |
| Strict reference AQI preservation | Passed on real data plus byte/regression checks |
| Environmental and concentration marts, source quality | Passed on real data |
| Iceberg schemas, pinned outputs and Trino reads | Passed on real data |
| Test release/timeline publication and idempotent replay | Passed on real data |
| Canonical reference daily serving projection | Passed on real data |
| Model AQI integration into historical serving projection | Not applicable; not implemented in this pilot |
| Failure injection, correction/withdrawal/rollback scenarios | Not exercised; outside this one-day acceptance |
| Production pointers and existing Silver snapshots preserved | Passed on real data |

**The one-day Gold pilot passes and is ready for a bounded seven-day test.** This is not authorization or evidence for a full historical backfill, production rollout, model map integration or multi-year serving performance. No seven-day or historical backfill was started.

Machine-readable outcomes: [verification.json](one_day_live/verification.json), [serving-verification.json](one_day_live/serving-verification.json). All real query SQL, snapshots and execution statistics are retained for reproduction.
