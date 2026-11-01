# Six-pollutant CAMS model AQI v2 — validation, 2026-10-31

> Hồ sơ theo thời điểm nghiệm thu. Log/ảnh và kết quả trung gian đã được dọn; các kết quả dưới đây không phải một lần kiểm tra mới. Xem [chính sách lưu bằng chứng](../../README.md).

> Current runtime supports only six-pollutant V2. PM-only methods are rejected with HTTP 422. Historical snapshots remain intact. This report also consolidates the former V2-only retirement note.

**Implemented and verified on real Silver data.** The current model method uses
PM2.5, PM10, CO, NO2, SO2 and O3. Production data was not reset or backfilled.

## Method and scientific interpretation

- Method: `cams-model-aqi-trapezoidal-v2`.
- Profile: `cams_model_six_pollutants_v2`.
- Source contract: `cams-eac4-hourly-model-v2.json`.
- Estimated concentration remains `(C_t+C_t+1h)/2`, interval `[t,t+1h)`;
  derivation `cams-trapezoidal-hourly-mean-v1` is unchanged.
- Hourly PM uses the original 12 fixed-slot NowCast. CO/NO2/SO2/O3 use each
  eligible estimated interval mean, with the original 1h breakpoint basis.
- Daily PM uses 24 estimated concentration means; CO/NO2/SO2 use their maximum
  qualifying estimated 1h value. Daily O3 evaluates maximum 1h and maximum
  rolling 8h sub-indices with the existing conservative completeness gates.
- Overall AQI uses the maximum qualifying raw sub-index then decimal half-up,
  with eligible PM still required. Category/color and dominance rules are unchanged.
- No monthly averaged AQI, filling of missing endpoints, additional Silver unit
  conversion, relaxed QC, or source temporal-support rewrite was introduced.

This is **Model-estimated AQI based on CAMS EAC4**, not official station AQI.
PM retains `model_surface`; gases retain `model_level_60`. V2 deliberately includes
these gases as model-level reanalysis estimates, as requested. It does **not**
claim that level 60 has been validated as equivalent to a monitoring-station
surface measurement. Interpolation/model/spatial uncertainty remains unquantified.
The reference VN_AQI engine and breakpoint files are byte-identical to Git HEAD;
SHA256 evidence is in `six_pollutant_live/reference-preservation.json`.

The historical PM-only facts and snapshots remain immutable, but their active
contracts, execution path and UI/API selection were retired. Archived V1 tools
and contract copies were removed during cleanup. Existing model fact keys include
method/profile, so historical rows were not relabeled or overwritten. The separate
trapezoidal-derivation V1 and reference VN_AQI V1 identifiers remain valid.

## Real execution

- Reporting day: **2003-01-03, Asia/Ho_Chi_Minh**.
- Scope: `[2003-01-02T17:00Z, 2003-01-03T17:00Z)`.
- Input halo: `2003-01-02T06:00Z` through `2003-01-03T17:00Z`, inclusive, 36 hourly endpoints.
- Dataset: `5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f`, EAC4-hourly-v1.
- Namespace: `gold_test_model_aqi_six_1day`; test channel `model_aqi_1day`.
- Existing real Silver snapshots only; no Landing/Bronze/Silver processing.
- Actual Spark run: **47.359 seconds**, local[1], driver 2 GiB.
- Release: `111933beccdaa58970902474a6d034572ece6a9c89b16b7733a174aee5b70869`.

The real job wrote 4,896 unchanged instantaneous concentration values and 4,896
trapezoidal intervals. Independent reconstruction from pinned Silver arrays and
265 intersection weights matched every value and estimated interval. All source
facts remain within the reporting scope; halo is input only.

| Result | Real verified count |
|---|---:|
| Valid hourly overall model AQI | 816 / 816 |
| Hourly component sub-indices (six × 816) | 4,896 |
| Valid gas hourly components (four × 816) | 3,264 |
| Valid daily overall model AQI | 34 / 34 |
| Daily component bases (seven × 34, including both O3 bases) | 238 |
| Valid daily gas bases | 170 |
| Reference hourly AQI | 816 NULL, unchanged eligibility |
| Reference daily AQI | 34 NULL, unchanged eligibility |

The independent oracle imports no production AQI/derivation functions. It
calculates estimated interval means, PM NowCast, all six breakpoint mappings,
24-hour concentration means/maxima, every O3 rolling8h window, rounding,
dominance, categories/colors, completeness and earliest computability. All
comparisons passed. There were no O3 eight-hour above-domain cases in this day;
original reference tests retain that boundary coverage.

Compared with PM-only calculations from the same inputs, rounded AQI increased
in **15 hourly slots** and **6 daily province slots**. O3 is the raw dominant
pollutant in 17 hourly slots and 8 daily provinces; a dominant raw index can still
round to the same displayed AQI. This demonstrates that gas indices actively
participate in the result, rather than merely being stored.

| Province | Period | Timestamp/date | PM-only comparison | Six-pollutant AQI | Dominant |
|---|---|---|---:|---:|---|
| 01 | hourly | 2003-01-02T17:00:00.000Z | 165 | 165 | pm25 |
| 01 | hourly | 2003-01-03T16:00:00.000Z | 500 | 500 | pm10 |
| 48 | hourly | 2003-01-02T17:00:00.000Z | 58 | 58 | pm25 |
| 48 | hourly | 2003-01-03T16:00:00.000Z | 40 | 40 | pm25 |
| 56 | hourly | 2003-01-02T17:00:00.000Z | 40 | 40 | pm25 |
| 56 | hourly | 2003-01-03T16:00:00.000Z | 34 | 34 | pm25 |
| 01 | daily | 2003-01-03 | 216 | 216 | pm25 |
| 48 | daily | 2003-01-03 | 37 | 41 | o3 |
| 56 | daily | 2003-01-03 | 37 | 42 | o3 |

Full per-pollutant raw sub-indices and exact executed SQL/statistics are in
v2_only/verification.json (`v2_only/verification.json`, bản tạm đã dọn).

## API, Airflow, UI and compatibility

- Gold CLI and `silver_cams_to_gold` now explicitly use the v2 source contract.
  Real Airflow DagBag import verified the generated command. Subsequent real
  one-day DAG acceptance is recorded in [Airflow readiness](../airflow_readiness/VALIDATION.md).
- `/api/gold/model-aqi` and the calendar support only V2, with explicit method
  and profile filters. Requests for retired methods return HTTP 422 before a
  Gold query; no silent substitution occurs.
- The calendar UI exposes the six-pollutant model and strict reference method.
- Real ASGI → FastAPI → Trino checks return Da Nang daily AQI **41** for V2,
  including the same published day in the twelve-month calendar.
- Existing reference concentration marts remain separate. This update does not
  claim that every existing dashboard/map already defaults to model AQI.

Real API evidence: [api-verification.json](v2_only/api-verification.json).
The first acceptance invocation used the default air_quality channel with a test
namespace published to model_aqi_1day and returned 503; the harness was corrected
to use its actual test channel. The final test passed without a service fallback.

## Regression and publication evidence

- Gold: **60 passed, 58 subtests passed**.
- Backend: **66 passed, 3 skipped** after V1 retirement; full suite including ASGI ran outside the
  restricted sandbox. Existing httpx TestClient deprecation warning remains.
- Airflow config: **19 passed**; real DagBag command contract check passed.
- Frontend: **5 test files passed**, TypeScript/production build passed.
- Reference engine/breakpoint byte comparison and `git diff --check` passed.
- Replay returned the same release ID and output snapshot mapping.
- The old PM-only pilot retains its historical rows. Retired API/calendar method
  requests are now rejected with HTTP 422, as verified in the retained V2 summary.
- Production current-release mappings and timeline pointers match the earlier
  baseline exactly. No CAMS production reset, historical backfill or native-source
  publication was run.

Input snapshots:

```json
{
  "nessie.silver.admin_boundary": 2881525427966311540,
  "nessie.silver.admin_unit": 6072349120931029302,
  "nessie.silver.cams_cube_standard": 5172333380665022782,
  "nessie.silver.cams_cube_standard_source": 8078056174898903242,
  "nessie.silver.cams_grid": 1059032710422897454,
  "nessie.silver.cams_grid_point": 249329265874789882,
  "nessie.silver.dataset": 4178771060506678062,
  "nessie.silver.ingestion_run": 7855398175343449892
}
```

Output snapshots verified through actual Trino reads:

| Table | Snapshot ID |
|---|---:|
| bridge_cams_region_weight | 8869530600848168509 |
| bridge_source_variable_metric | 8341813664487311998 |
| dim_admin_unit | 883202208456305401 |
| dim_air_quality_series | 8945075973833821492 |
| dim_aqi_method | 1893633529923349028 |
| dim_date | 6094991712932356838 |
| dim_geo_component | 2761210200342676495 |
| dim_hour | 5660730327355970633 |
| dim_location | 1046976971018374347 |
| dim_metric | 1708536252835577546 |
| fact_air_quality_hourly | 5598314195138806992 |
| fact_air_quality_hourly_estimated | 1706079887075776636 |
| fact_aqi_daily | 1061552182608895980 |
| fact_aqi_hourly | 8629226025918322513 |
| fact_aqi_pollutant_daily | 6011389297979598790 |
| fact_aqi_pollutant_hourly | 7973565345566965712 |
| fact_environmental_hourly | 5498140638555065651 |
| fact_model_aqi_daily | 810949704967029047 |
| fact_model_aqi_hourly | 7676129020857045279 |
| mart_air_quality_daily | 2039229694341169772 |
| mart_air_quality_hourly | 6381821727888873588 |
| mart_air_quality_monthly | 3615436756204219678 |
| mart_environmental_daily | 1419332717485277833 |
| mart_environmental_monthly | 2389955968469507225 |
| mart_source_quality_daily | 5903061421581803972 |
| ref_aqi_breakpoint | 3499300261050431638 |

Final numerical/API outcomes are in [v2_only](v2_only/); original Spark build/replay logs remain in [six_pollutant_live](six_pollutant_live/). The original
PM-only one-day report remains historical evidence; this report supersedes its
method scope for future runs. A production recomputation through the updated DAG
is required to replace existing production results with v2; that destructive/full
historical action was not executed as part of this code change.
