# Dimensional Gold schema

Generated from `spark/jobs/lakehouse/schema.sql` and `core.KEYS`. Regenerate with
`python3 scripts/document_gold_schema.py`. All eighteen data tables participate
in each complete publication; publication/current are metadata.

## fact_aqi_hourly

Source-specific overall hourly AQI.

- Grain: One series and UTC hour slot.
- Logical key: `series_id`, `hour_start_utc`.
- Relationships: dim_series.series_id.
- Source mapping: CAMS model; WAQI actual-hour selection; Ninjas scheduled slot.
- Consumers: Dashboard and hourly station/province charts.
- Partition: `months(hour_start_utc)`.
- Incremental behavior: source-adapter keyed updates; complete source withdrawal/deletion semantics remain under validation.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| series_id | STRING | no |
| hour_start_utc | TIMESTAMP | no |
| value | DOUBLE | yes |
| quality_status | STRING | no |
| missing_reason | STRING | yes |
| policy_version | STRING | no |
| lineage_json | STRING | no |

## fact_aqi_daily

Daily AQI with explicit kind, coverage and eligibility.

- Grain: One series and Vietnam local day.
- Logical key: `series_id`, `local_date`.
- Relationships: dim_series.series_id; dim_date.local_date.
- Source mapping: CAMS model; WAQI native overall; provider eligible slot mean.
- Consumers: Daily charts, heatmaps, calendar.
- Partition: `months(local_date)`.
- Incremental behavior: native daily scope replacement; CAMS/provider source-adapter updates require separate withdrawal validation.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| series_id | STRING | no |
| local_date | DATE | no |
| value | DOUBLE | yes |
| value_kind | STRING | no |
| sum_hourly_aqi | DOUBLE | yes |
| valid_hours | INT | yes |
| expected_hours | INT | yes |
| coverage_ratio | DOUBLE | yes |
| coverage_kind | STRING | yes |
| is_eligible | BOOLEAN | no |
| quality_status | STRING | no |
| missing_reason | STRING | yes |
| policy_version | STRING | no |
| lineage_json | STRING | no |

## fact_aqi_period

Daily sum/count/mean, calendar coverage and extrema.

- Grain: One series, monthly/yearly grain and local period start.
- Logical key: `series_id`, `period_grain`, `period_start`.
- Relationships: dim_series.series_id.
- Source mapping: Eligible daily AQI.
- Consumers: Monthly/yearly charts and Expert analysis.
- Partition: `years(period_start)`.
- Incremental behavior: exact affected-key/scope replacement; disappeared rows deleted.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| series_id | STRING | no |
| period_grain | STRING | no |
| period_start | DATE | no |
| period_end | DATE | no |
| sum_daily_aqi | DOUBLE | no |
| valid_days | INT | no |
| expected_days | INT | no |
| coverage_ratio | DOUBLE | no |
| value | DOUBLE | yes |
| minimum_daily_aqi | DOUBLE | yes |
| maximum_daily_aqi | DOUBLE | yes |
| quality_status | STRING | no |
| policy_version | STRING | no |
| lineage_json | STRING | no |

## stg_metric_period

Internal stage; never a backend fallback.

- Grain: One series, metric, grain and UTC period start.
- Logical key: `series_id`, `metric`, `granularity`, `period_start_utc`.
- Relationships: dim_series.series_id.
- Source mapping: CAMS normalized fields and provider IAQI.
- Consumers: Internal dimensional projection only.
- Partition: `months(period_start_utc)`.
- Incremental behavior: source-adapter keyed updates; complete source withdrawal/deletion semantics remain under validation.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| series_id | STRING | no |
| metric | STRING | no |
| granularity | STRING | no |
| period_start_utc | TIMESTAMP | no |
| period_end_utc | TIMESTAMP | no |
| value | DOUBLE | yes |
| unit | STRING | no |
| sum_value | DOUBLE | yes |
| valid_samples | INT | no |
| expected_samples | INT | no |
| minimum | DOUBLE | yes |
| maximum | DOUBLE | yes |
| quality_status | STRING | no |
| aggregation_policy | STRING | no |
| lineage_json | STRING | no |

## dim_location

Geographic identity and independently validated province association.

- Grain: One geographic or source-backed immutable request-point identity.
- Logical key: `location_id`.
- Relationships: dim_series.location_id.
- Source mapping: Silver location.
- Consumers: All dashboards, maps, station/province detail.
- Partition: unpartitioned.
- Incremental behavior: content-selective complete identity projection.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| location_id | STRING | no |
| location_type | STRING | no |
| province_id | STRING | yes |
| source_location_id | STRING | yes |
| latitude | DOUBLE | yes |
| longitude | DOUBLE | yes |
| display_name | STRING | no |
| geographic_mapping_status | STRING | no |
| spatial_representation | STRING | no |
| valid_from | DATE | yes |
| valid_until | DATE | yes |
| metadata_json | STRING | no |

## dim_admin_unit

Versioned province identity.

- Grain: One province and boundary version.
- Logical key: `admin_unit_id`.
- Relationships: dim_boundary.admin_unit_id.
- Source mapping: Silver geography.
- Consumers: Maps and administrative filters.
- Partition: unpartitioned.
- Incremental behavior: content-selective complete identity projection.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| admin_unit_id | STRING | no |
| admin_code | STRING | no |
| admin_name | STRING | no |
| admin_level | STRING | no |
| parent_admin_unit_id | STRING | yes |
| boundary_version | STRING | no |
| valid_from | DATE | yes |
| valid_until | DATE | yes |

## dim_boundary

Geometry, islands and boundary provenance.

- Grain: One administrative boundary component.
- Logical key: `boundary_id`.
- Relationships: dim_admin_unit.admin_unit_id.
- Source mapping: Silver geography.
- Consumers: Maps and geography API.
- Partition: unpartitioned.
- Incremental behavior: content-selective complete identity projection.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| boundary_id | STRING | no |
| admin_unit_id | STRING | no |
| geography_id | STRING | no |
| province_id | STRING | no |
| component_id | STRING | no |
| name | STRING | no |
| component_kind | STRING | no |
| boundary_wkb | BINARY | no |
| boundary_sha256 | STRING | no |
| source_file_id | STRING | no |

## dim_source

Provider/model/inventory distinction.

- Grain: One source dataset identity.
- Logical key: `source_id`.
- Relationships: dim_series.source_id; fact_emission.dataset_source_id.
- Source mapping: Silver series and emission.
- Consumers: Source filters and provenance.
- Partition: unpartitioned.
- Incremental behavior: content-selective complete identity projection.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| source_id | STRING | no |
| dataset_id | STRING | no |
| source_system | STRING | no |
| dataset_version | STRING | yes |
| source_type | STRING | no |
| collection_method | STRING | no |
| temporal_resolution | STRING | no |
| data_origin | STRING | no |

## dim_series

Compatible analytical lane with active interval.

- Grain: One dataset/location/method/applicability identity.
- Logical key: `series_id`.
- Relationships: dim_source.source_id; dim_location.location_id; dim_aqi_method.method_id.
- Source mapping: Silver series.
- Consumers: Every historical consumer.
- Partition: unpartitioned.
- Incremental behavior: content-selective complete identity projection.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| series_id | STRING | no |
| source_id | STRING | no |
| location_id | STRING | no |
| location_grain | STRING | no |
| spatial_representation | STRING | no |
| method_id | STRING | no |
| applicability_profile | STRING | no |
| temporal_support | STRING | no |
| active_from | DATE | yes |
| active_until | DATE | yes |

## dim_metric

Prevent index/concentration/unit identity collisions.

- Grain: One metric/unit/verification identity.
- Logical key: `metric_id`.
- Relationships: Measurement/IAQI/emission/regulatory facts.metric_id.
- Source mapping: Metric stage, native observation and emission.
- Consumers: Metric selectors and units.
- Partition: unpartitioned.
- Incremental behavior: content-selective complete identity projection.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| metric_id | STRING | no |
| metric_code | STRING | no |
| metric_name | STRING | no |
| metric_category | STRING | no |
| canonical_unit | STRING | yes |
| value_kind | STRING | no |
| temporal_aggregation_policy | STRING | no |
| unit_verification_status | STRING | no |

## dim_aqi_method

Explicit scientific method identity.

- Grain: One method/origin/applicability identity.
- Logical key: `method_id`.
- Relationships: dim_series.method_id.
- Source mapping: Silver series.
- Consumers: AQI selection, categories, provenance.
- Partition: unpartitioned.
- Incremental behavior: content-selective complete identity projection.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| method_id | STRING | no |
| method_name | STRING | no |
| method_version | STRING | no |
| aqi_origin | STRING | no |
| applicability_profile | STRING | no |
| calculation_policy | STRING | no |

## dim_date

Leap-year-aware calendar.

- Grain: One Vietnam local calendar date.
- Logical key: `local_date`.
- Relationships: fact_aqi_daily.local_date.
- Source mapping: Complete calendar years spanning daily AQI.
- Consumers: Heatmaps and period selection.
- Partition: unpartitioned.
- Incremental behavior: content-selective complete identity projection.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| local_date | DATE | no |
| date_id | INT | no |
| day | INT | no |
| month | INT | no |
| quarter | INT | no |
| year | INT | no |
| days_in_month | INT | no |
| is_leap_year | BOOLEAN | no |

## fact_pollutant_measurement

Physical/native values distinct from IAQI.

- Grain: One series, metric identity, grain and period start.
- Logical key: `series_id`, `metric_id`, `granularity`, `period_start_utc`.
- Relationships: dim_series.series_id; dim_metric.metric_id.
- Source mapping: CAMS concentrations/columns; native provider evidence.
- Consumers: Pollutant charts and Expert analysis.
- Partition: `months(period_start_utc)`.
- Incremental behavior: exact affected-key/scope replacement; disappeared rows deleted.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| series_id | STRING | no |
| metric_id | STRING | no |
| metric | STRING | no |
| granularity | STRING | no |
| period_start_utc | TIMESTAMP | no |
| period_end_utc | TIMESTAMP | no |
| value | DOUBLE | yes |
| unit | STRING | no |
| sum_value | DOUBLE | yes |
| valid_samples | INT | no |
| expected_samples | INT | no |
| minimum | DOUBLE | yes |
| maximum | DOUBLE | yes |
| quality_status | STRING | no |
| aggregation_policy | STRING | no |
| temporal_support | STRING | no |
| native_value | DOUBLE | yes |
| native_unit | STRING | yes |
| unit_verification_status | STRING | no |
| lineage_json | STRING | no |

## fact_environmental_measurement

Verified fields and explicit native uncertainty.

- Grain: One series, metric identity, grain and period start.
- Logical key: `series_id`, `metric_id`, `granularity`, `period_start_utc`.
- Relationships: dim_series.series_id; dim_metric.metric_id.
- Source mapping: CAMS atmosphere/wind; provider native weather.
- Consumers: Weather charts and Expert analysis.
- Partition: `months(period_start_utc)`.
- Incremental behavior: exact affected-key/scope replacement; disappeared rows deleted.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| series_id | STRING | no |
| metric_id | STRING | no |
| metric | STRING | no |
| granularity | STRING | no |
| period_start_utc | TIMESTAMP | no |
| period_end_utc | TIMESTAMP | no |
| value | DOUBLE | yes |
| unit | STRING | no |
| sum_value | DOUBLE | yes |
| valid_samples | INT | no |
| expected_samples | INT | no |
| minimum | DOUBLE | yes |
| maximum | DOUBLE | yes |
| quality_status | STRING | no |
| aggregation_policy | STRING | no |
| temporal_support | STRING | no |
| native_value | DOUBLE | yes |
| native_unit | STRING | yes |
| unit_verification_status | STRING | no |
| lineage_json | STRING | no |

## fact_pollutant_iaqi

Native pollutant IAQI in AQI units.

- Grain: One series, metric identity, grain and period start.
- Logical key: `series_id`, `metric_id`, `granularity`, `period_start_utc`.
- Relationships: dim_series.series_id; dim_metric.metric_id.
- Source mapping: WAQI and Ninjas components.
- Consumers: Provider pollutant history and station detail.
- Partition: `months(period_start_utc)`.
- Incremental behavior: exact affected-key/scope replacement; disappeared rows deleted.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| series_id | STRING | no |
| metric_id | STRING | no |
| metric | STRING | no |
| granularity | STRING | no |
| period_start_utc | TIMESTAMP | no |
| period_end_utc | TIMESTAMP | no |
| value | DOUBLE | yes |
| unit | STRING | no |
| sum_value | DOUBLE | yes |
| valid_samples | INT | no |
| expected_samples | INT | no |
| minimum | DOUBLE | yes |
| maximum | DOUBLE | yes |
| quality_status | STRING | no |
| aggregation_policy | STRING | no |
| temporal_support | STRING | no |
| native_value | DOUBLE | yes |
| native_unit | STRING | yes |
| unit_verification_status | STRING | no |
| lineage_json | STRING | no |

## fact_emission

Signed reported quantities at one hierarchy level.

- Grain: One canonical source inventory record.
- Logical key: `record_id`.
- Relationships: dim_source.source_id via dataset_source_id; dim_metric.metric_id.
- Source mapping: Climate TRACE.
- Consumers: Admin/Public emissions maps and charts.
- Partition: `years(period_start)`.
- Incremental behavior: exact affected-key/scope replacement; disappeared rows deleted.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| record_id | STRING | no |
| dataset_source_id | STRING | no |
| metric_id | STRING | no |
| dataset_id | STRING | no |
| aggregation_level | STRING | no |
| source_id | STRING | yes |
| source_type | STRING | yes |
| sector | STRING | yes |
| subsector | STRING | yes |
| gas | STRING | no |
| period_start | DATE | no |
| period_end | DATE | no |
| period_status | STRING | no |
| quantity | DOUBLE | yes |
| unit | STRING | yes |
| unit_status | STRING | no |
| latitude | DOUBLE | yes |
| longitude | DOUBLE | yes |
| source_file_id | STRING | no |
| source_record | STRING | no |
| batch_id | STRING | no |

## fact_data_quality

Source-specific coverage and eligibility.

- Grain: One series and local day.
- Logical key: `series_id`, `local_date`.
- Relationships: dim_series.series_id.
- Source mapping: Daily AQI quality state.
- Consumers: Quality panels and diagnostics.
- Partition: `months(local_date)`.
- Incremental behavior: exact affected-key/scope replacement; disappeared rows deleted.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| series_id | STRING | no |
| local_date | DATE | no |
| expected_observations | INT | yes |
| valid_observations | INT | yes |
| coverage_ratio | DOUBLE | yes |
| coverage_kind | STRING | no |
| is_eligible | BOOLEAN | no |
| quality_status | STRING | no |
| missing_reason | STRING | yes |
| policy_version | STRING | no |

## fact_regulatory_exceedance

Threshold/window evidence; no fabricated compliance.

- Grain: One series, metric, local date and standard.
- Logical key: `series_id`, `metric_id`, `local_date`, `standard_version`.
- Relationships: dim_series.series_id; dim_metric.metric_id.
- Source mapping: Eligible concentration evidence or explicit unavailable state.
- Consumers: Admin exceedance evidence.
- Partition: `months(local_date)`.
- Incremental behavior: exact affected-key/scope replacement; disappeared rows deleted.

| Column | Spark / Iceberg type | Nullable |
| --- | --- | --- |
| series_id | STRING | no |
| metric_id | STRING | no |
| local_date | DATE | no |
| standard_version | STRING | no |
| averaging_window | STRING | no |
| evaluated_concentration | DOUBLE | yes |
| threshold | DOUBLE | yes |
| exceedance | BOOLEAN | yes |
| duration_hours | DOUBLE | yes |
| coverage_ratio | DOUBLE | yes |
| quality_status | STRING | no |
| missing_reason | STRING | no |
| evaluation_kind | STRING | no |

## Provider request-point history

API Ninjas point IDs derive from the source key and exact canonical decimal request coordinates; collector target UUIDs are provenance. Coordinates never identify an administrative province. Distinct configurations retain distinct locations/series and overlapping slots without implicit averaging or supersession. Exact decimal coordinates, declared province and collector UUIDs are in metadata_json; verified province_id is independent. Series active intervals describe observed request-day support, not inferred lifetime validity. Location validity dates stay NULL without an authoritative effective-time contract. See [complete lineage and migration](DATA_LINEAGE.md). No table or publication-pin count changed.

## Publication metadata

`publication` stores publication_id, parent_id, operation, snapshot/input/policy/validation JSON
and published_at. `current` stores the unique history channel, publication_id, exact pins and
published_at. Both are unpartitioned. See [publication contract](PUBLICATION.md).

<!-- location-final-verification -->

The completed request-point migration changes no table or pin count. Provider quarantine replacement matches normalized UTC clocks; native component revision IDs derive from source revisions, while batch lineage remains operational provenance. Current source availability is scoped per provider. Use the publication verification commands in [run from scratch](../RUN_FROM_SCRATCH.md) to check all 28 pins.
