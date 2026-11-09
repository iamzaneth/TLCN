# Expert workspace v1

Implemented locally in the existing React/FastAPI application. The statistical workspace is a monthly descriptive-analysis MVP, complemented by Live monitoring and reusable historical browsing at the available cadences. This is not the complete P2/P3 blueprint.

## Routes and access

- `/expert`: question cards, shared filters, analysis overview.
- `/expert/live`: existing WAQI/API Ninjas Live map, streaming notification/reconciliation and polling fallback, filters and details; no Admin diagnostics or Admin API calls.
- `/expert/history`: existing historical dashboard for CAMS (hour/day/month, metrics, province map, trends, AQI calendar, comparison, observation CSV/SVG) plus an independent provider-history panel.
- `/expert/station`: existing station-history view inside the Expert shell; source key and name are retained from Live.
- `/expert/province/:code`: existing province detail view inside the Expert shell.
- `/expert/timeseries`: multiple province series and optional complete-window rolling mean.
- `/expert/distribution`: monthly-value histogram, min/max Box Plot, descriptive statistics.
- `/expert/seasonality`: year/month heatmap, monthly Box Plots and statistics across years.
- `/expert/correlation`: per-location Pearson matrix, pair details, scatter, Spearman and paired n.
- `/expert/spatial`: year vs previous-year difference map, deltas and both coverages.
- `/expert/availability`: month availability matrix and per-series coverage/statistics.
- `/expert/standards`: explicit QCVN readiness limitations. This is explanatory guidance, not a record-level eligibility query or exceedance result.

All Expert pages require the existing authenticated `expert` or `admin` role. Backend endpoints independently use `require_expert`, which revalidates the caller's profile through existing Supabase authorization. Public/admin route changes already present in the working tree were preserved.

## Live → History → Analysis

The Expert shell supplies consistent navigation across monitoring, browsing and statistics. Live uses the existing shared Live store and its streaming/polling lifecycle. It runs in the public-data mode, so Expert does not inherit Admin diagnostics or operations permissions.

History reuses `UserDashboard` and `ProviderHistory`. These read the existing public scientific-data APIs (`/api/dashboard`, `/api/gold/*`); their underlying data was already public. Private statistical analysis still calls the independently protected `/api/expert/*` endpoints. No Admin endpoint is reused or weakened.

Province links from Expert Live open CAMS historical browsing for that province, explicitly labeled as model history rather than continuation of the provider series. WAQI station links open `/expert/station` and retain `source_key` and `name`. Existing Public/Admin link targets retain their default behavior through a contextual navigation provider.

CAMS history restores and synchronizes province, metric, cadence, dates, source, timeline and compatibility in the URL. Live source/freshness filters remain separate from historical model source. Compatible historical selection can be transferred through the explicit analysis link or the analytics menu. The UI explains that full calendar months replace hour/day bounds before analysis; the source metric and publication timeline are retained. An all-country history selection requires the user to choose 1–8 provinces rather than silently selecting a subset. AQI and custom series/method selections that the monthly API cannot represent do not get an automatic analysis link.

The provider panel independently selects published source/series/method, pollutant, province, and optional hour bounds. Bounds are entered in Vietnam time and sent with explicit UTC offsets; the end is exclusive, as in the existing Gold history API. Paging uses server cursors and resets when filters change. CSV is explicitly **current-page only**, with query/publication metadata. Missing AQI stays blank/“—”, and missing publication scopes are reported. Provider AQI is never passed to the CAMS statistical workspace as concentration.

## Data contract

`GET /api/expert/catalog`: published CAMS source, metrics with source units, locations, monthly cadence, publication timeline and available bounds. Native metadata's exclusive observation end is converted to the inclusive Vietnam-local calendar end.

`POST /api/expert/analysis`: one shared analytical result supporting all modules. Request fields:

```json
{
  "source": "cams",
  "locations": ["01", "48"],
  "metrics": ["pm25", "t2m"],
  "start": "2024-01-01",
  "end": "2025-12-31",
  "min_coverage": 0.8,
  "min_pairs": 6,
  "rolling_window": 3,
  "comparison_year": 2025,
  "timeline_id": "<published timeline from catalog>"
}
```

Location and metric IDs must come from the catalog. Limits: 8 locations, 4 metrics, year difference at most 30, full calendar-month bounds. AQI and non-CAMS sources are intentionally unsupported. Non-Gold mode returns 503 rather than demo data. A source outage, unpublished timeline or incompatible selection does not produce fabricated observations.

The response contains `query`, `series`, `correlations`, `metadata`, and `limitations`. Each series contains monthly points (including nulls), statistics, eligibility, seasonal groups, histogram and optional year comparison. Metadata contains the timeline/generation, source units, timezone, method version and calculation timestamp.

## Scientific conventions

- Coverage = valid monthly values / every requested calendar month. This **does not measure native hourly completeness**. Missing entire months count in the denominator.
- All descriptive statistics are over valid monthly aggregates. Their mean gives equal weight to months; it is not an annual mean weighted by hours or an official regulatory mean. Any duplicate province-month contributions are merged with valid source sample weights first.
- Quantiles use linear interpolation at `(n−1)p` (type 7); standard deviation uses `n−1`.
- The initial 80% coverage and 6-pair defaults are editable exploratory settings, not validated regulatory thresholds.
- Rolling mean requires every month in a consecutive window. Missing values remain gaps.
- Pearson/Spearman match exactly by province and month, using complete pairs. Spearman uses average tied ranks. Constant or insufficient series return null with a reason. Different units are permitted for correlation, with units on each axis; values are never treated as equivalent quantities.
- Year comparison uses the current year's calendar-month support for both years, requires adequate coverage on both sides, and returns null percent when the baseline is zero. Both years must be queried. Map colors are symmetric around zero; excluded/unselected regions stay gray. The map uses the existing province boundaries.
- Provincial model aggregates are not station measurements. Correlation does not establish cause. Monthly summaries cannot establish QCVN exceedances.

## Reproducibility and UX

Draft filters are separate from applied results. Changes show a notice until Analysis is submitted. Requests abort on unmount and ignore canceled responses; result exports remain tied to the applied configuration.

The configuration is encoded in the URL, without session tokens. Shared configurations restore filters and retain the selected publication timeline; users must explicitly analyze again. This saves a configuration, **not an immutable result snapshot**. The catalog may change; incompatible or withdrawn historical publications can fail explicitly.

CSV exports **all selected series and months**, including blank missing values, and embeds metadata, query and limitations as the first three rows. The fourth row is the observation header. Chart SVG exports include metadata; the button says "SVG chính" because composite panels export their main SVG. JSON exports the configuration and provenance for local use. Tables paginate at 50 rows and provide an alternative to visual charts. External recipients still require Expert access.

## Deferred scope

No server-side saved analyses, sharing ACL, notes, PDF reports, hourly/3-hour analysis, arbitrary A/B ranges, anomaly detection, model–observation validation, emission analysis or actual QCVN exceedance calculation is claimed. These need separate persistence or data/method readiness work. The current QCVN page deliberately contains no fabricated counts.

## Verification

Backend tests use small independent examples for gaps, quantiles, rolling windows, paired correlation, constants, zero baselines, coverage exclusions, invalid requests, publication matching, timezone boundaries, authorization and demo rejection. Browser tests use explicitly synthetic **test-only** fixtures to exercise Expert navigation, dirty filters, exports, mobile, source errors and denial of Public accounts. No production data is mocked by application code.

Commands:

```sh
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_expert.py backend/tests/test_auth_authorization.py backend/tests/test_analytics.py -q
npm --prefix frontend run build
npm --prefix frontend test
cd frontend
npm run test:e2e -- e2e/expert.spec.ts
```

Live Gold/Supabase integration must be validated in the configured deployment; browser fixtures establish UI behavior, not production data availability.

Latest local verification: production build passed; 20 backend tests plus 6 subtests passed; 3 Expert browser tests passed, including exported CSV gaps/SVG method metadata and mobile layout. The general frontend unit suite reported a failure in `tests/live.test.mjs:106` (expected Live error-message substring); the failing test was reproduced in isolation. It does not exercise Expert code. The original broad run was interrupted after that failure left timers pending; the entire frontend unit suite is therefore not claimed as passing.

Verification for Live/History extension: browser coverage includes real fixture streaming revisions, province/cadence restoration across reload, monthly-analysis handoff, station identity, provider UTC bounds/cursors/CSV, non-Expert denial and mobile widths. Navigation unit tests cover secret exclusion, malformed inputs, source separation and Vietnam month-boundary conversion. As before, browser data is test-only; production source availability is not established by these tests.

Live/History verification result: production build passed; 16 targeted navigation/calendar/map unit tests passed; 12 browser tests passed across Expert analysis, Live/History handoff, provider paging/exports, mobile and Public route regression. The general frontend unit-suite limitation documented above remains outside this change; it was not reported as fixed.

## Task-based navigation

The Expert sidebar now starts with **Tổng quan**, followed by three groups: **Dữ liệu** (Live / Streaming, Lịch sử), **Phân tích** (Chuỗi thời gian, Phân bố, Mùa vụ, Tương quan, Không gian), and **Chất lượng & phương pháp** (Độ phủ dữ liệu, Điều kiện QCVN). Meaningful icons replace ordinal numbers; overview cards use the same icon vocabulary. Station/province detail routes highlight History.

On desktop the sidebar stays visible when the content scrolls and its navigation area can scroll on short displays. At 900px and below, a compact bar shows the current section and opens a modal navigation drawer. The drawer supports Escape, outside dismissal, keyboard focus containment/return, background scroll locking and reset when resized to desktop. Analytical module changes retain their existing filters/results and return the content to the top. Live/History transitions continue using the established source-aware URL helpers.
