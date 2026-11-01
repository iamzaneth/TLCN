# Backend Gold dashboard

FastAPI chỉ phục vụ dashboard từ published Gold qua Trino. Không dùng sample runtime.

Xem [hướng dẫn chạy](../docs/dashboard/run-dashboard.md), [Gold runbook](../lakehouse/gold/RUNBOOK.md) và [báo cáo kiểm thử](../reports/dashboard/gold-only/REPORT.md).

Parquet repositories và ETL được giữ cho test/nghiên cứu; không được đăng ký trong runtime factory.

Gold model AQI: `/api/gold/model-aqi?resolution=daily&start=<offset timestamp>&end=<offset timestamp>&admin_code=<code>`
returns the separately versioned CAMS six-pollutant model method (v2), explicit origin/profile/derivation,
status/reason, earliest computability, provenance and pinned timeline. Add
`timeline_id` and `compatibility_id` for reproducible lane selection. Hourly
requests are bounded to 31 days, daily to 366; response and snapshot budgets
remain enforced. An unpublished model method is reported as unavailable scope.

`/api/gold/history` daily/monthly uses `gold_serving_manifest` only for an exact
resolved timeline. Projected v3 cursors pin the snapshot and use keysets; old
cursors retain the canonical path. Monthly statistics remain sample-weighted;
AQI is never averaged monthly. Projection availability does not imply that model
AQI has been integrated into reference concentration marts.

Model AQI defaults to `cams-model-aqi-trapezoidal-v2` (PM2.5, PM10, CO, NO2, SO2, O3). Retired PM-only requests are rejected with 422; only v2 is supported. The route never combines versions or substitutes one for the other. Gas model-level support remains explicit in provenance.
