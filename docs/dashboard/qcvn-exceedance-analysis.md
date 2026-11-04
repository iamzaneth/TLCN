# Phân tích vượt ngưỡng quy chuẩn

## Implementation scope and current result

`/user/exceedances` and `/admin/exceedances` add a separate concentration eligibility workspace. Existing Live AQI polygon/WAQI marker semantics and Historical Gold publication are unchanged. No production records are created or modified.

**The current production adapters admit no regulatory evaluation windows.** The page is an eligibility dashboard with an independently tested interval analysis engine, not a completed positive-exceedance visualization product. Unknown exceedances are null, never zero. Rankings, concentration/limit charts, positive event timelines, magnitude distributions and exceedance map coloring remain unavailable until a source supplies the necessary evidence. The calendar explicitly displays no valid evaluations; it does not invent daily averages.

## Verified regulation

Checked on 2026-11-04:

- [Official circular record](https://vanban.chinhphu.vn/?classid=1&docid=207647&pageid=27160&typegroupid=6): Circular 01/2023/TT-BTNMT, issued 2023-03-13, effective 2023-09-12.
- [QCVN 05:2023/BTNMT original PDF](https://datafiles.chinhphu.vn/cpp/files/vbpq/2023/3/01-btnmt-qc05.pdf): clauses 1.3.6–1.3.10 and Table 1, PDF pages 4–5. Nm³ refers to 25°C and absolute 760 mmHg.

Versioned registry: `backend/app/services/exceedances/registry.py`, `qcvn05-table1-v1`. End dates are exclusive; dates use Vietnam local time.

| Pollutant | 1 hour | 8 hours | 24 hours | Annual |
| --- | ---: | ---: | ---: | ---: |
| SO2 | 350 | — | 125 | 50 |
| CO | 30000 | 10000 | — | — |
| NO2 | 200 | — | 100 | 40 |
| O3 | 200 | 120 | — | — |
| TSP | 300 | — | 200 | 100 |
| PM10 | — | — | 100 | 50 |
| PM2.5 | — | — | 50 before 2026; 45 from 2026-01-01 | 25 |

All limits are µg/Nm³. There are 18 registry rows, including both dated PM2.5 daily versions. CO2, PM1 and unsupported periods have no threshold. Only Table 1 basic pollutants are implemented.

`retrospective`: “Đối chiếu hồi cứu theo QCVN 05:2023/BTNMT”. Before 2023-09-12, use the initial selected reference; later PM2.5 changes remain dated. This asserts no historical legal violation. `applicable`: supported only on/after 2023-09-12; earlier requests return 422 because predecessor regulations are unverified. Windows spanning an internal threshold change are rejected rather than assigned an arbitrary limit.

## Eligibility and real sources

| Source | Native semantics | Current disposition |
| --- | --- | --- |
| WAQI | Overall AQI and pollutant IAQI | NOT_EVALUABLE: indices are not concentrations |
| API Ninjas | Provider concentrations in µg/m³, collector snapshots; no actual observation clock | NOT_EVALUABLE: reference volume and validated interval averaging unverified |
| CAMS Gold | Modeled native samples; daily available-sample concentration means, µg/m³ | NOT_EVALUABLE: reference-volume compatibility and regulatory interval means not established |

[API Ninjas official documentation](https://api-ninjas.com/api/airquality) specifies µg/m³ for all six concentration fields, including CO. It does not establish QCVN normalization or a validated 1-hour mean. Collector cadence does not supply those semantics. No weather-based conversion is applied to these records.

CAMS physics uses local atmospheric density; gas level 60 is not verified station surface equivalence. Existing model AQI trapezoidal interpolation is a separate project methodology, not independent measured hours. Neither its derived AQI nor native point samples enter this engine as validated hourly means. The existing Gold AQI method and publication contracts remain untouched.

Candidate API records retain source, location, province, native value/unit, observation and collection clocks, modeled/index/unknown measurement type, averaging basis, exclusion reasons and publication identity. Live uses only the current validated cache generation. Missing concentrations still count in location × selected pollutant candidate slots; missing-clock records remain diagnostics. Historical uses returned published province/day × pollutant slots. Unpublished days and absent rows are unknown, outside that record denominator. This is **not** a percentage of all expected observations or elapsed time.

## Interval engine

`backend/app/services/exceedances/engine.py` is a reusable, non-HTTP engine. No public upload endpoint accepts untrusted observations. Production source adapters deliberately cannot call it with an invented interval contract.

Input observations require timezone-aware interval and collection clocks, concentration, explicit reference basis, measurement type, quality, interpolation status, provenance and published identity where relevant. Eligible inputs are validated 1-hour interval means, on whole-hour boundaries, with no interpolation. Unknown measurement type fails closed. Different source/location/pollutant/publication series are isolated; mixed unit/provenance contracts fail closed.

Normalization accepts µg/Nm³ only with verified QCVN reference conditions. Actual-volume µg/m³ conversion requires independently verified conversion semantics and same-observation positive temperature/pressure:

`C_standard = C_actual × T_actual / 298.15 × 101325 / P_actual`.

Unsupported units, unknown bases, absent pressure/temperature and nonfinite/negative concentrations fail closed. Conversion is per observation before averaging, never from monthly weather or unmatched surface fields.

Project analytical completeness policy: **100% distinct valid hourly intervals**. This is not a claimed official completeness requirement. No filling or interpolation. Duplicates, even identical ones, reject affected windows; no undocumented correction precedence is selected. Input order does not affect results.

- 1h: one validated hour.
- 8h: complete rolling eight-hour means, advance one hour, bounded by query interval. This is a project analytical anchoring choice, not an asserted official convention.
- 24h: Vietnam calendar day, 00:00–24:00; equivalent UTC start is 17:00 on previous day.
- Annual: full Vietnam calendar year, every hourly interval required, including leap day. Partial years produce no full annual window.

Strict Decimal comparison before display rounding: `value > limit`. Amount is `max(value − limit, 0)`, ratio `value/limit`, percentage `max((ratio − 1) × 100, 0)`. Equality is not exceedance. A valid modeled input remains INDICATIVE; measured intervals may be COMPARABLE under the supplied contract. Neither status certifies legal noncompliance.

Hourly adjacent exceeding intervals form episodes; missing or invalid hours split them. Only hourly intervals report observed hours. Daily consecutive means form day streaks, not continuous exposure. Overlapping 8-hour windows retain individual intervals and never sum into exposure hours. A succeeding valid non-exceeded interval establishes an end. Otherwise end state is unknown unless the latest supported end is within one hour of now; the latter engine freshness policy must be reviewed for a future production source. There are currently no production ongoing events.

## APIs and performance

GET endpoints:

- `/api/standards/catalog`: sourced registry, supported policies, analytical completeness/window method.
- `/api/exceedances/summary`
- `/api/exceedances/locations`
- `/api/exceedances/timeline`
- `/api/exceedances/calendar`
- `/api/admin/exceedances/quality`

Analysis endpoints currently share the typed `Analysis` envelope: candidate totals, eligible count/percentage, nullable exceedance metrics, reasons, paginated candidates, empty evaluated windows/events, scope and publication identity. No claims of positive-event support are made by endpoint names.

Required `start`, `end` are inclusive local dates, at most 367 calendar days. Optional filters: `mode`, `period`, `policy`, `source`, `pollutant`, `province_code`, `location_id`, `timeline_id`, `compatibility_id`, `sort`. `limit` 1–200, default 50; bounded `offset`. Invalid ranges/policies/source combinations return 422; unavailable source returns 503 without demo/other-source fallback. Admin exposes only read-only diagnostics, matching existing admin authorization semantics.

Live reuses the validated generation and does not fetch per-location history or reverify Storage on every interaction. Gold uses existing bounded daily snapshot-pinned dashboard reads (existing row cap), never mutable intermediate tables. Explicitly pinned timeline requests use an eight-entry process-local cache, keyed by service identity, publication, compatibility, source, dates, resolution and registry version. This is a raw diagnostic projection cache, independent of pollutant/period filtering. Latest selection is deliberately resolved afresh. Responses use no-store; no independent cache of interpreted windows exists yet. Live SSE cannot invalidate this Gold cache.

Server-side pagination bounds response size; Gold candidate filtering currently happens after the bounded daily read. This is suitable for the current small provincial series, not a future station-scale multi-year exceedance mart. No new Gold artifact or publication procedure was introduced.

## Interface

Both roles have mode/date/pollutant/source/province-code/period/policy controls, candidate sorting/pagination, source clocks and native units, location detail with province-map navigation, daily selection and explicit insufficient-data timeline. Admin adds eligibility percentage and exclusion reason bars. Filter changes clear stale displayed results and cancel pending requests. Source failures have retry states. There is no fabricated concentration/limit line, green missing calendar day, ranking or exceedance choropleth.

## Validation

- Backend: 160 passed, 18 skipped (environment/data-gated existing tests), one Starlette/httpx deprecation warning. New synthetic fixtures cover thresholds, strict equality/precision, conversion, unsupported sources/units, local UTC boundaries, missing/duplicates/order, leap year/full annual completeness, hourly gaps/staleness, daily streaks, overlapping 8-hour windows, modeled labels and bounded published Gold reads.
- Frontend unit runner: 9 test files passed. ESLint and production build passed.
- Existing Playwright regression: 22 passed, preserving Live/Historical/maps/streaming behaviors.
- New browser suite: 8 passed. Checks User/Admin, sorting, details, calendar, failures and document overflow at 1920, 1440, 1280, 1024, 768, 390 and 360 pixels. Fixtures are explicitly non-production and ineligible.
- Real-data Chrome operational suite: 8 passed, both roles at all seven widths, with a separate Historical timeline/model-attribution check. No API interception or production writes. Mobile table uses a bounded scroll area; document overflow checks pass.
- Read-only real API verification: Live PM2.5 returned 63 candidates (29 WAQI, 34 API Ninjas), zero eligible, unknown exceedance count. Gold 2024-01-01–02 returned 68 modeled candidates, zero eligible, published timeline `e51d94a97c323bfc0196f908b28fb1ca396cde7e219ec718a41b6cc939a7c8c8`.

## Outstanding evidence and feature limits

To enable positive results, implement a source contract proving reference-volume compatibility, interval concentration support, completeness and provenance, then wire admitted observations into the engine. Reusing interpolated AQI products or renaming µg/m³ is insufficient. Historical model estimates may justify a separately reviewed INDICATIVE integration with explicit physics/temporal assumptions; this implementation does not assume that review has occurred.

Remaining feature work dependent on that integration: positive result charts, ranked distributions/trends, actual event timeline rendering, status/completeness filters over evaluated windows, evaluated location detail API and optional attributed exceedance map. No eligible-data production integration or positive result browser test can currently substantiate those capabilities. This limitation is explicit rather than fabricated.
