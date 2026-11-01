# Gold-only dashboard implementation and validation

> Hồ sơ theo thời điểm nghiệm thu. Log/ảnh và kết quả trung gian đã được dọn; các kết quả dưới đây không phải một lần kiểm tra mới. Xem [chính sách lưu bằng chứng](../../README.md).

Date: 2026-10-31. Branch: `main`. Initial working tree: only untracked `tools/`, preserved.
No commits, publication, ingestion, backfill or snapshot mutation were performed.

## Repository audit

| Existing function | Actual issue | Cause | Relevant files | Change |
|---|---|---|---|---|
| User/Admin compatibility API | Samples were the default runtime | Parquet default and registered factory branch | config.py, factory.py | Gold default; Parquet runtime registration removed; research/test readers retained |
| Source mode | Frontend could disagree with backend | Optional Vite source flag | resolution.ts | Frontend always Gold |
| Map and analytics | Map used concentration/period statistics | Selected analysis metric and periodSnapshots passed to map | UserDashboard, AdminDashboard, VietnamProvinceMap | AQI-only default; actual backend snapshot and explicit timestamp |
| Hover | Only one metric, clipped Leaflet tooltip risk | Tooltip inside map container | ProvinceBoundaryLayer | Viewport-clamped portal, six pollutants, metadata, detail link, keyboard focus and delayed dismissal |
| Historical API | No compact daily calendar projection | Frontend would need hourly history | gold routes, new calendar.py | Bounded daily-only projection, pinned timeline, missing dates, duplicate series rejection |
| Environmental Gold | 14 published variables absent from serving | Only six pollutant compatibility projection | serving.py, ProvinceDetail | Read-only manifest-pinned environmental endpoint; physical metadata included |
| Admin layout | Height could collapse with added CSS | Leaflet absolute children and flex sizing | index.css, VietnamProvinceMap | Retained existing min-height/flex/ResizeObserver; browser-verified map height |
| Error changes | Old successful data could survive a failed query | useTemporalData retained last data | useTemporalData.ts | Return data only for current successful key; expose Gold 503 detail |
| Analytics tests | Temporal query depended on source setting | Legacy Parquet-only branch | dashboard route | Forward bounded temporal query independently of injected repository |

Reviewed App, User/Admin pages, AdminAnalytics, geography/dashboard/analytics features, selectors,
temporal/resolution/types, theme, FastAPI setup/config/routes, factory, Gold/Parquet repositories,
schemas/services, Gold DDL/contracts/jobs and both retained migration/readiness reports.
UX references inspected: [WAQI map](https://waqi.info/) and [province history structure](https://aqicn.org/city/vietnam/da-nang/).
These are UX references only; their US AQI observations are not imported.

## Before / after

Before: compatibility endpoints could instantiate local sample Parquet; UI independently chose a
source mode and passed selected concentration statistics to the map.

After: `/api/dashboard` and `/api/admin/dashboard` instantiate Gold only. GoldHistoryRepository
resolves a disjoint immutable timeline; all related reads use snapshot maps and source compatibility.
The map receives backend snapshots at one common timestamp. Analysis remains concentration sample
statistics over the selected period. AQI is never averaged across periods or provinces.

Both dashboards reuse existing filter toolbar, request cache, AbortController, breadcrumb, charts,
Leaflet map and ResizeObserver. Selected province state controls map outline, filters, analysis,
information card and lazy calendar. Mobile selection opens a bottom panel with close action.
Detail links open normal anchors in a new tab and retain source/compatibility/timeline.

## Real Gold publication (VERIFIED WITH REAL GOLD)

The old readiness report's `production_air_quality_releases: 0` is historical, not current.
Read-only live audit found:

- Schema/channel: `iceberg.gold` / `air_quality`.
- Current release: `5285b89a18a8f854a7678c720ab3572cc27ff4167418777b1c3ef4ccc45f6e9a`.
- Timeline: `647f9cc7ce16571e8cc5904268506f846a16f123b0176c063ce630fa585023e5`, 601 manifest segments.
- Published history bounds reported by API: 2002-12-31T17:00Z through 2026-01-01T17:00Z exclusive.
  This is a publication envelope, not a claim of continuous coverage or complete daily AQI.
- Current release scope: 2025-12-30T17:00Z through 2026-01-01T17:00Z exclusive.
- Latest observed snapshot returned by dashboard: 2025-12-31T21:00Z (2026-01-01 04:00 Vietnam).
- Source `cams`; all 34 provinces returned. **All current calculated AQI values are NULL.**
- Calendar for province `01`: February 2025–January 2026, 365 dates, **0 eligible AQI days**.
- Environmental endpoint: 14 actual metrics at the same release/time.
- Separate `native_sources` release exists. Provider native AQI and emission quantities are not
  merged into calculated concentration/VN_AQI series.

Evidence: manifest/map audit (`live-audit.json`, bản tạm đã dọn), real API checks (`api-real.json`, bản tạm đã dọn).
Large lists were compacted to counts, SHA-256 and representative rows; these are inspection evidence,
not UI data files. Neither frontend nor backend imports these reports.

Environmental registry served per row (unit comes from Gold, no frontend inference):

| Metrics | Gold unit | Physical quantity |
|---|---|---|
| pm1 | ug/m3 | mass_concentration |
| aod550 | 1 | optical_depth |
| co_column, no2_column, o3_column, so2_column | mg/m2 | column_mass |
| t2m, d2m, t_model | degC | temperature |
| sp, mslp | hPa | pressure |
| u10, v10 | m/s | wind_component |
| q_model | kg/kg | specific_humidity |

Vertical support, dataset ID, temporal support, QC and input provenance remain in endpoint rows.
CO concentration is served as `ug/m3`, independently of `co_column` (`mg/m2`).

## API contracts (IMPLEMENTED)

Existing Gold map/history/catalog/quality/distribution endpoints remain authoritative. No duplicate
history or map API was added. Compatibility dashboard accepts `timeline_id` for pinned drill-down.

`GET /api/gold/provinces/{admin_code}/aqi-calendar`

Query: months 1–12 (default 12), optional `end` local anchor date, source, series_id, method_version,
applicability_profile, compatibility_id, timeline_id.
Response: province_code, start inclusive, end exclusive, months, calendar_timezone,
published_timeline_id, valid_days and one row/local date. Row fields include date, nullable aqi/category,
quality_status/missing_reason, source, series_id, aqi_origin, method_version, release_id when published.
The interval is generated from the latest selected publication month, not system time. Leap years and
absent/unpublished days are retained. No hourly archive is returned.

`GET /api/gold/environmental?admin_code=01&release_id=...&at=...`

Required pinned release and offset-aware time. Returns published_release_id, hour_start_utc and
metric rows with unit, physical_quantity, value, dataset, vertical/temporal support, QC and lineage.
Only tables in the manifest may be read; absent table → 503. Out-of-release time → 422.
Query has exact province/time filters and maximum 100 returned rows; ambiguity exceeds limit → 422.

SQL identifiers are allowlisted, string literals escaped with existing Gold helpers, integer limits
bounded. Calendar reads one pollutant carrier (`pm25`) because overall daily AQI repeats on pollutant
rows. It rejects duplicate province/day series rather than choosing arbitrarily. It paginates existing
Gold history with a maximum 64-page scan budget. Missing publications and withdrawals remain missing.

Compatibility UI retains its existing inclusive end convention; Gold history/calendar use exclusive
end. Default compatibility hourly window is 7 days, daily/monthly 366 days. Existing 31-day hourly and
366-day daily explicit-window validation remains. No formulas in Silver/Gold/AQI were changed.

## UI and calculations (IMPLEMENTED)

- User map-first layout, six-color AQI legend, neutral NULL areas, selected province card and lazy
  calendar; metric selection drives analysis independently of AQI map.
- Admin analytics layout, concentration ranking/trend, valid province count, retained Gold source
  quality/daily AQI distribution and compatible year comparison. No national or monthly AVG(AQI).
- `/user/province/:code` and `/admin/province/:code`: summary, six pollutants, hourly/daily trends,
  missing gaps, 12 calendar months, category day counts, environmental snapshot and source metadata.
- Calendar day selection requests that daily interval on the same timeline; NULL stays NULL.
- Concentration means retain valid sample weighting. Ranking uses period concentration statistics;
  map cards use the explicitly labelled snapshot. Environmental values are read directly, no conversion.
- AQI map, card, calendar and badges share `aqiLevel`; boundaries tested at 0/50/51/100/101/150/
  151/200/201/300/301. Negative/nonfinite/missing values are unavailable. Colors exactly
  #00E400, #FFFF00, #FF7E00, #FF0000, #8F3F97, #7E0023. No interpolation of health colors.
- No monthly AQI, daily average of hourly AQI, frontend gas density, CO2 concentration inference,
  environmental AQI inputs or emission unit relabelling is implemented.

## Validation

| Check | Result | Exit | Evidence |
|---|---|---|---|
| Backend pytest | 55 passed, 3 skipped, one dependency deprecation warning | 0 | log (`backend-tests-escalated.txt`, bản tạm đã dọn) |
| Frontend node test | 5 test entry files passed, including VN AQI boundaries | 0 | log (`frontend-tests.txt`, bản tạm đã dọn) |
| ESLint | No errors/warnings | 0 | log (`lint.txt`, bản tạm đã dọn) |
| TypeScript + Vite build | Passed | 0 | log (`build.txt`, bản tạm đã dọn) |
| ASGI with real Trino | User/Admin/daily/calendar/environmental all HTTP 200 | 0 | API evidence (`api-real.json`, bản tạm đã dọn) |
| Browser six widths | User, Admin, province at 360/390/768/1024/1440/1920 | 0 | [geometry/errors](browser.json) |
| Browser interactions | Keyboard selection, detail href, lazy calendar, day drill-down, resize, Admin detail, injected 503 | 0 | [results](interactions.json) |
| Diff whitespace | Passed | 0 | git diff --check |

TESTED WITH FIXTURES: Gold outage → 503 with no fallback; calendar leap year, zero AQI, missing dates,
ambiguous series rejection; environmental missing manifest/out-of-scope; category boundary tests.
The frontend 503 injection is confined to automated browser validation; it is not production fallback.

VERIFIED WITH REAL GOLD: default User/Admin, one historical daily interval, 34-province snapshots,
NULL-AQI UI, province detail/calendar, 14 environmental variables, timeline and release metadata.
Browser evidence includes no page JavaScript errors and no page horizontal overflow. Admin map
height is approximately 581 px at 1440/1920, aligned to the paired charts, rather than a blank region.
Screenshots are adjacent (`-user-*`, `-admin-*`, `-user-province-01-*`).

Sandbox initially denied sockets/browser launch and stalled TestClient. These checks were rerun with
approved execution outside the sandbox. The initial `backend-tests.txt` contains only an interrupted
sandbox progress prefix; `backend-tests-escalated.txt` is the completed regression result.

## Remaining limits / status

BLOCKED: Real eligible calculated AQI verification. Current published CAMS instantaneous source is
scientifically ineligible. All-gray map and missing calendar are correct. Six-color non-null behavior
is tested with fixtures, not claimed as real eligible production AQI. Provider native daily indices
remain separate; no station/proxy publication was manufactured.

NOT IMPLEMENTED: Complete filter persistence/Back-Forward via URL on main dashboards (province deep
links retain semantic scope); separate environmental time-series picker in dashboard toolbar
(environmental snapshot is available in province details); provider native AQI calendar selector;
full screen-reader audit, distributed cache/load benchmarks and production hosting certification.
Existing admin annual/priority compatibility arrays remain explicitly empty if Gold supplies no
such estimates; meaningful concentration ranking is computed from published sample statistics.
No annual exposure or emissions values were fabricated to populate those fields.

The three existing skipped backend tests remain skips; this task does not claim those paths passed.
Gold pipeline/Silver/physics/source files were not changed. Existing backend ETL/scientific regression
passed; Spark pipeline was not rerun because no pipeline code changed. Immutable data is untouched.
This is **not a production-readiness certification**.

## Changed files

See exact change inventory (`FILES.txt`, bản tạm đã dọn). New files: calendar repository/tests; typed Gold client;
AQICalendarHeatmap, ProvinceCalendarPreview, ProvinceInformation, GoldScopeSelector; ProvinceDetail;
AQI frontend tests; reproducible browser checker; this report and evidence. No sample, Landing,
Bronze, Silver, published Gold, research data or pre-existing `tools/` files were deleted.
