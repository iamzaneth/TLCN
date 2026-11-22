# Expert workspace audit

## Scope and ownership

- `ExpertWorkspace.tsx`: catalog/draft/applied state, API analysis cache, module composition, summary/annual/monthly tables, CSV/JSON/SVG exports.
- `ExpertCharts.tsx`: timeseries interaction, distribution, seasonality, availability and correlation visualizations.
- `ExpertFilters.tsx`: shared draft configuration, presets, apply/reset, advanced methodology controls.
- `ExpertShell.tsx` / `expertNavigation.css`: existing desktop collapse preference and mobile focus-trapped drawer.
- `ExpertOverview.tsx`: catalog and 24-month API preview; `ExpertStandards.tsx`: registry and regulatory ineligibility.
- `ExpertBrowsing.tsx`: live/history/provider/station/province compositions reuse dashboards outside this feature.
- Existing analysis routes: overview, timeseries, distribution, seasonality, correlation, spatial, availability, standards. No implemented anomalies module; none added.

## Findings before implementation

1. Tables already use one semantic HTML table, but every `th` is left aligned and every `td` right aligned. Numeric headers and values therefore have different visual anchors. Auto sizing, no column definitions, long status text and nowrap exacerbate this on 13-column statistics tables. No explicit tooltip definitions or keyboard scroll affordance.
2. Statistics headers and data are maintained as separate positional arrays. Although current mapping matches, a later reorder can silently mislabel a field.
3. A line chart has three full-width sliders; lookup starts with no visible selected month, and an unset cursor uses the first month in the slider but no result/marker. Month lookup is buried after the chart and cannot jump directly by year/month.
4. Timeseries renders all requested metrics vertically even though a displayed-metric selector already exists. Units are separated correctly; this separation must be retained.
5. Every route stacks primary visualization, full statistics, annual disclosure, monthly disclosure and metadata. Correlation additionally stacks all province matrices, pair list and scatter. Distribution stacks a box plot and all histograms; seasonality stacks province heatmaps.
6. Repeated route links duplicate the sidebar above results. A 1250px filter breakpoint places Apply in a new row. Overview switches to one column at 1250px and stretches cards to match heights.
7. Styles have repeated late overrides for filter grids/zoom controls. Borders, typography and responsive table behaviors need explicit ownership rather than additional specificity patches.
8. Missing values use an em dash, but coverage appends `%` even to missing values. API has nullable values and eligibility; it does not expose distinct per-month invalid reasons, so UI must not invent them.

## Scientific contract

`POST /api/expert/analysis` consumes `Config`; `Series.statistics` provides named mean/median/std/quantile/minimum/maximum fields. Backend returns a complete calendar with nullable monthly points, valid/expected count, eligibility, monthly cadence, timezone, source, timeline, generation and method metadata. Coverage measures month availability, not native hourly completeness. PM2.5 uses the API's published concentration unit; regulatory eligibility remains blocked for monthly CAMS. This refactor does not change backend calculations, roles, exports or query scope.

Browser regression uses explicitly synthetic intercepted API responses only in test automation, never as a runtime fallback or replacement for published data.

## Implemented layout and reusable components

- `ExpertDataTable` + `ExpertColumn<T>`: one fixed-layout semantic table and colgroup; named field/accessor, width, alignment, visibility, row-header and tooltip configuration. Used for the statistics, spatial comparison, annual, paginated monthly, standards and representative-point tables. Correlation matrices and heatmaps keep their specialized semantics.
- `statisticsColumns`, `spatialColumns`, `annualColumns`, `monthlyColumns`: labels and accessors live together. Main statistics columns total 1695px minimum; wide content scrolls inside the table. Sticky province cells and sticky headers have separate stacking levels. Numeric cells and headings share right alignment/padding and tabular numerals. Table text increased from 11px to 12px. Locale is `vi-VN`; descriptive statistics display three decimals and coverage one decimal. Rounding affects display only.
- `ExpertMonthControls` + calendar-key helpers: two groups for the chart's viewing range and current lookup month, explicit `MM/YYYY`, direct native month inputs, previous/next, applied-data boundaries, range clamping and timezone context. A selected month always exists when calendar points exist, including missing-only series. Chart hover/click and controls update the same cursor/details; lookup and metric switching reuse loaded data.
- `ExpertTabs`: controlled local tabs with arrow/Home/End navigation, labels, focus and mounted inactive panels. Shared result views are visualization, statistics/conditions, annual, monthly and provenance/method. Metric selection remains available in every view. CSV includes every applied metric; SVG includes provenance and can export the primary chart from a data tab.
- Timeseries now uses the existing metric selector instead of vertically stacking every variable. Each metric retains its own unit/scale. It reuses `useChartWidth` and measured text sizing so axes remain readable on mobile without shrinking an entire desktop SVG.
- Distribution separates box plot and histograms/IQR into related local views. Seasonality selects a province while preserving the shared color domain. Correlation uses one selected-province matrix beside its scatter and puts the complete pair table in a disclosure. Availability keeps its month matrix, including missing-value buttons and workflow links.
- Overview cards no longer stretch to the tallest neighbor and remain two columns longer. Its preview remains mounted and can be reopened when an applied analysis is being read. Filters use the width better; presets and advanced parameters share one disclosure, while Apply/Reset remain primary actions. Dirty draft and applied-result state remain distinct.
- Source/cadence/timezone/unit and scientific limitations remain outside result tabs, with a visible warning for ineligible series. Complete provenance, generation, publication, aggregation and coverage definitions remain inspectable in the method view and exports. Standards never infer regulatory exceedance from monthly CAMS.
- Sidebar routes/groups, role guards, collapse persistence and mobile focus trap are retained. Desktop height now fits below the header; duplicate desktop CSS overrides were consolidated and the toggle identifies its controlled navigation.
- Additional browsing audit: CAMS history already has comparison/observation disclosures and a properly aligned observation table, so those components were retained. Provider history already paginates and uses bounded scrolling; numeric AQI columns were aligned explicitly. Expert province/station pages had a second layer of page padding, now removed only for Expert. Live/history map sizing is bounded by viewport context. Representative-point tables now reuse the table foundation and continue to distinguish source AQI from native concentration.

## Measured page height

Chromium, 1440 × 900 CSS pixels, same explicit test API contract, 3 provinces × 2 metrics × 24 months (2024–2025), applied results, default result view. Before/after values are `document.documentElement.scrollHeight`; tabs/disclosures are closed by default. These measure the primary reading path, not a claim that secondary content was deleted or that every task completes in one screen.

| Module | Before (px) | After (px) | Reduction | Viewport-heights before → after |
|---|---:|---:|---:|---:|
| timeseries | 2466 | 1307 | 47.0% | 2.74 → 1.45 |
| distribution | 2092 | 1116 | 46.7% | 2.32 → 1.24 |
| seasonality | 2115 | 1040 | 50.8% | 2.35 → 1.16 |
| correlation | 2806 | 1253 | 55.3% | 3.12 → 1.39 |
| spatial | 1824 | 1239 | 32.1% | 2.03 → 1.38 |
| availability | 1552 | 1020 | 34.3% | 1.72 → 1.13 |

Raw evidence: [before measurements](before-measurements.json), [after measurements](after-measurements.json), [30 responsive checks](responsive-results.json).

## Validation

Completed on 2026-11-19:

- `npm --prefix frontend run lint` — passed.
- `npm --prefix frontend run typecheck` — passed.
- `npm --prefix frontend test` — 6 unit/component tests passed: calendar bounds/year transitions/leap months; locale/null/invalid/zero formatting; all nine statistic field mappings plus counts/coverage; semantic table/visibility/empty rows; comparison/annual/monthly null states; disconnected chart geometry across missing months.
- `npm --prefix frontend run build` — TypeScript and Vite production build passed (243 modules).
- `git diff --check` — passed.
- `backend/.venv/bin/python frontend/tests/expert_workspace_browser.py` — full browser suite passed; 30 analysis-module × viewport combinations at 1440, 1280, 1024, 768 and 390px; statistics/annual/monthly/method tabs checked for page overflow. Header/body dimensions, alignment, sticky province behavior and keyboard table scrolling verified. Standards checked at all five widths. No JavaScript page errors.
- Browser functional checks passed for direct month selection, previous/next, range clamping, metric synchronization, absence of lookup API calls, missing month details, local-tab keyboard navigation, province/matrix selection, histogram bin count, monthly sorting/pagination and dirty draft versus applied exports.
- Export downloads checked: CSV row count/raw numeric precision/provenance, JSON applied configuration, SVG metadata. Eight-province statistics cover long numbers, different name lengths and a missing-only series.
- Loading, pre-analysis empty, missing-only results, source error and retry, unauthorized user/anonymous redirect and retained navigation/deep links were exercised. Browser timezone `America/Los_Angeles` still shows the API calendar month and `Asia/Ho_Chi_Minh` context.
- Browsing smoke checks passed for overview, Live, provider history with zero/null AQI, a representative point with native concentration missing, and published-source-unavailable states in province/WAQI station screens at 1440 and 390px.
- Focused keyboard Enter and touch-emulated previous-month interactions passed, including the December/January boundary and no page overflow.
- Targeted browser checks after final accessibility fixes passed for seasonality/availability heatmap keyboard scrolling at all five widths and right alignment of availability coverage headers/body. Pointer month selection and export regression also passed.

Reproduce using Node 24, the installed frontend dependencies and Python Playwright from `backend/.venv`. Start Vite on port 5174 (`npm --prefix frontend run dev -- --host 127.0.0.1 --port 5174`); override with `EXPERT_TEST_URL` if needed. The harness uses the configured public Supabase project URL only to seed an isolated test browser session; profile and analytical API calls are intercepted in the test. It does not change app authentication or introduce runtime sample data. Focused options: `--interactions`, `--matrices`, `--states`, `--smoke`.

## Screenshots

- [Before timeseries desktop](before-timeseries-desktop.png) / [after](after-timeseries-desktop.png).
- [Before distribution desktop](before-distribution-desktop.png) / [after](after-distribution-desktop.png).
- [Eight-province statistics desktop](after-statistics-desktop.png).
- [Month lookup mobile](after-timeseries-mobile.png) / [statistics mobile](after-statistics-mobile.png).

## Limits

- Browser responses are explicitly synthetic regression fixtures. No authenticated production analytical session was supplied, so this is not a live published-data acceptance test or independent verification of the backend's scientific calculations. Runtime still calls the existing production API; no backend code or statistical calculation changed.
- Tested in Chromium, including keyboard and mobile viewport behavior; Safari/Firefox, physical devices and a real screen reader were not exercised. Native month-picker popup language follows browser/OS behavior; adjacent month/range labels are explicitly formatted as MM/YYYY.
- Current monthly API exposes nullable values and series eligibility but no distinct per-month invalid-reason contract. The UI retains missing and ineligible meanings and does not invent a quality diagnosis; provider quality fields remain intact. Defensive formatting of non-finite numbers does not imply the API supplies an invalid-value classification.
- Wide statistical tables intentionally need horizontal scrolling; annual/monthly tables use a bounded data region and monthly pagination. There is no implemented anomalies route, so none was added.

## Changed files

- [frontend/package.json](../../frontend/package.json)
- [frontend/src/features/expert/ExpertCharts.tsx](../../frontend/src/features/expert/ExpertCharts.tsx)
- [frontend/src/features/expert/ExpertDataTable.tsx](../../frontend/src/features/expert/ExpertDataTable.tsx)
- [frontend/src/features/expert/ExpertFilters.tsx](../../frontend/src/features/expert/ExpertFilters.tsx)
- [frontend/src/features/expert/ExpertMonthControls.tsx](../../frontend/src/features/expert/ExpertMonthControls.tsx)
- [frontend/src/features/expert/ExpertOverview.tsx](../../frontend/src/features/expert/ExpertOverview.tsx)
- [frontend/src/features/expert/ExpertPointDetail.tsx](../../frontend/src/features/expert/ExpertPointDetail.tsx)
- [frontend/src/features/expert/ExpertShell.tsx](../../frontend/src/features/expert/ExpertShell.tsx)
- [frontend/src/features/expert/ExpertStandards.tsx](../../frontend/src/features/expert/ExpertStandards.tsx)
- [frontend/src/features/expert/ExpertTabs.tsx](../../frontend/src/features/expert/ExpertTabs.tsx)
- [frontend/src/features/expert/ExpertWorkspace.tsx](../../frontend/src/features/expert/ExpertWorkspace.tsx)
- [frontend/src/features/expert/expert.css](../../frontend/src/features/expert/expert.css)
- [frontend/src/features/expert/expertDataTable.css](../../frontend/src/features/expert/expertDataTable.css)
- [frontend/src/features/expert/expertNavigation.css](../../frontend/src/features/expert/expertNavigation.css)
- [frontend/src/features/expert/formatting.ts](../../frontend/src/features/expert/formatting.ts)
- [frontend/src/features/expert/tableColumns.tsx](../../frontend/src/features/expert/tableColumns.tsx)
- [frontend/src/features/expert/temporal.ts](../../frontend/src/features/expert/temporal.ts)
- [frontend/src/features/live/LiveDashboard.tsx](../../frontend/src/features/live/LiveDashboard.tsx)
- [frontend/src/features/live/ProviderHistory.tsx](../../frontend/src/features/live/ProviderHistory.tsx)
- [frontend/src/pages/ProvinceDetail.tsx](../../frontend/src/pages/ProvinceDetail.tsx)
- [frontend/src/pages/StationDetail.tsx](../../frontend/src/pages/StationDetail.tsx)
- [frontend/tests/expert.test.mjs](../../frontend/tests/expert.test.mjs)
- [frontend/tests/expert_workspace_browser.py](../../frontend/tests/expert_workspace_browser.py)
- [frontend/tests/register-typescript.mjs](../../frontend/tests/register-typescript.mjs)

Audit artifacts are all contained in `docs/expert-ui-audit/` (this report, measurements, responsive results and seven PNG screenshots).
