# Frontend visual review

The baseline is commit `548f67e` from `update-dag-v2`. Public Live and historical screens used local services. Protected screens used isolated browser fixtures. A screenshot captures the first viewport unless marked as an inspection.

| Workflow | Before, desktop | After, desktop | After, mobile |
|---|---|---|---|
| Public Live | [1440px](screenshots/before-map-1440.png) | [1440px](screenshots/after-map-1440.png) | [390px](screenshots/after-map-390.png) |
| Selected station | [Live baseline](screenshots/before-map-1440.png) | [1440px](screenshots/after-map-selected-1440.png) | [Live mobile](screenshots/after-map-390.png) |
| Province record | [1440px](screenshots/before-province-1440.png) | [1440px](screenshots/after-province-1440.png) | [390px](screenshots/after-province-390.png) |
| Station history | [1440px](screenshots/before-station-1440.png) | [1440px](screenshots/after-station-1440.png) | [390px](screenshots/after-station-390.png) |
| Sign-in | [1440px](screenshots/before-login-1440.png) | [1440px](screenshots/after-login-1440.png) | [390px](screenshots/after-login-390.png) |
| Expert overview | [1440px](screenshots/before-expert-overview-1440.png) | [1440px](screenshots/after-expert-overview-1440.png) | [390px](screenshots/after-expert-overview-390.png) |
| Expert Live | [1440px](screenshots/before-expert-live-1440.png) | [1440px](screenshots/after-expert-live-1440.png) | [390px](screenshots/after-expert-live-390.png) |
| Expert representative point | [1440px](screenshots/before-expert-point-1440.png) | [1440px](screenshots/after-expert-point-1440.png) | [390px](screenshots/after-expert-point-390.png) |
| Expert historical lookup | [1440px](screenshots/before-history-1440.png) | [1440px](screenshots/after-history-1440.png) | [390px](screenshots/after-history-390.png) |
| Expert time series | [1440px](screenshots/before-timeseries-1440.png) | [1440px](screenshots/after-timeseries-1440.png) | [390px](screenshots/after-timeseries-390.png) |
| Expert distribution | [1440px](screenshots/before-expert-distribution-1440.png) | [1440px](screenshots/after-expert-distribution-1440.png) | [390px](screenshots/after-expert-distribution-390.png) |
| Expert seasonality | [1440px](screenshots/before-expert-seasonality-1440.png) | [1440px](screenshots/after-expert-seasonality-1440.png) | [390px](screenshots/after-expert-seasonality-390.png) |
| Expert correlation | [1440px](screenshots/before-expert-correlation-1440.png) | [1440px](screenshots/after-expert-correlation-1440.png) | [390px](screenshots/after-expert-correlation-390.png) |
| Expert spatial comparison | [1440px](screenshots/before-expert-spatial-1440.png) | [1440px](screenshots/after-expert-spatial-1440.png) | [390px](screenshots/after-expert-spatial-390.png) |
| Expert availability | [1440px](screenshots/before-expert-availability-1440.png) | [1440px](screenshots/after-expert-availability-1440.png) | [390px](screenshots/after-expert-availability-390.png) |
| Expert table inspection | [Statistics baseline](../expert-ui-audit/before-distribution-desktop.png) | [1440px](screenshots/after-expert-statistics-1440.png) | [390px](screenshots/after-expert-statistics-390.png) |
| Admin Historical | [1440px](screenshots/before-admin-1440.png) | [1440px](screenshots/after-admin-1440.png) | [390px](screenshots/after-admin-390.png) |
| Admin Operations | [1440px](screenshots/before-operations-1440.png) | [1440px](screenshots/after-operations-1440.png) | [390px](screenshots/after-operations-390.png) |
| Admin Emissions | [1440px](screenshots/before-emissions-1440.png) | [1440px](screenshots/after-emissions-1440.png) | [390px](screenshots/after-emissions-390.png) |
| Regulatory results | [1440px](screenshots/before-exceedances-1440.png) | [1440px](screenshots/after-exceedances-1440.png) | [390px](screenshots/after-exceedances-390.png) |
| QCVN registry and evidence | [1440px](screenshots/before-qcvn-1440.png) | [1440px](screenshots/after-qcvn-1440.png) | [390px](screenshots/after-qcvn-390.png) |

Additional mobile baselines are available for [Public Live](screenshots/before-map-390.png), [time series](screenshots/before-timeseries-390.png), [sign-in](screenshots/before-login-390.png), [Admin Historical](screenshots/before-admin-390.png), [Operations](screenshots/before-operations-390.png), [Emissions](screenshots/before-emissions-390.png), [regulatory results](screenshots/before-exceedances-390.png) and [QCVN](screenshots/before-qcvn-390.png).

## Browser measurements

[Mobile chart inspection](screenshots/after-expert-chart-detail-390.png) shows the temporal plot and month controls in the same viewport.

- [Public and Admin table geometry](table-geometry.json) includes shared Historical and selected-place tables.
- [Expert specialist table geometry](specialized-table-geometry.json) includes the heatmaps, paired observations and provider history.
- [Expert responsive checks](responsive-results.json) cover six modules at eight widths, including summary table alignment.
- [WCAG rules scan](accessibility.json) records the automated axe-core results and color-contrast nodes requiring manual evaluation.
