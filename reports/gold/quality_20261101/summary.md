# Gold quality audit 2026-11-01
Read-only Trino audit after silver_cams_to_gold completed at 06:22 UTC.

CAMS concentrations: 201,622 continuous UTC timestamps (2003-01-01 00:00 through 2025-12-31 21:00), 34 series, six pollutants. Expected = 201622 * 34 * 6 = 41,130,888; actual equal; value null = 0. Every pollutant/hour group has 34 rows. Environmental values: 95,972,072 rows = 201622 * 34 * 14; value null = 0.

Hourly mart: 5,304 value nulls over 26 padded hours outside source bounds. Estimated concentrations: 5,508 nulls (918 per pollutant), missing_endpoint. Model hourly AQI: 918 / 6,856,032 null (0.01339%), requires_eligible_pm. Model daily AQI: 68 / 285,668 null, confined to 2003-01-01 and 2026-01-01. Reference hourly/daily AQI entirely null by instantaneous CAMS eligibility policy; daily serving projection carries reference AQI, so its AQI is entirely null too.

Other native sources: WAQI provider_aqi null 277,475 / 899,215 (source_blank). Emission units null 86,400 aggregate, 161,920 source, 1,080 mart rows; aggregate unit_status unverified. These are separate from the CAMS rebuild.

All fact/mart/serve columns profiled in ../quality_live_20261101.json. Exact queries and output in ../quality_detail_20261101.json. Full distinct-key duplicate checks exceeded Trino local memory; uniqueness is not fully certified. No data was changed.

Canonical timeline: 601 segments, 0 discontinuities, 0 withdrawn segments.
