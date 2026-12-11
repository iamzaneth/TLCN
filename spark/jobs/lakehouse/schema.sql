-- TLCN AQ Lakehouse. Source archives never reside under these locations.
CREATE NAMESPACE IF NOT EXISTS nessie.aq_silver;
CREATE NAMESPACE IF NOT EXISTS nessie.aq_gold;
CREATE TABLE IF NOT EXISTS nessie.aq_silver.input_file (
 file_id STRING NOT NULL, dataset_id STRING NOT NULL, source_path STRING NOT NULL,
 sha256 STRING NOT NULL, bytes BIGINT NOT NULL, bronze_uri STRING NOT NULL,
 batch_id STRING NOT NULL, metadata_json STRING NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/silver/input_file' TBLPROPERTIES ('format-version'='2');
CREATE TABLE IF NOT EXISTS nessie.aq_silver.geography (
 geography_id STRING NOT NULL, province_id STRING NOT NULL, component_id STRING NOT NULL,
 name STRING NOT NULL, component_kind STRING NOT NULL, boundary_wkb BINARY NOT NULL,
 boundary_sha256 STRING NOT NULL, source_file_id STRING NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/silver/geography' TBLPROPERTIES ('format-version'='2');
CREATE TABLE IF NOT EXISTS nessie.aq_silver.location (
 location_id STRING NOT NULL, location_grain STRING NOT NULL, name STRING NOT NULL,
 province_id STRING, latitude DOUBLE, longitude DOUBLE, mapping_status STRING NOT NULL,
 spatial_representation STRING NOT NULL, metadata_json STRING NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/silver/location' TBLPROPERTIES ('format-version'='2');
CREATE TABLE IF NOT EXISTS nessie.aq_silver.series (
 series_id STRING NOT NULL, dataset_id STRING NOT NULL, source_system STRING NOT NULL,
 location_id STRING NOT NULL, location_grain STRING NOT NULL, method_version STRING NOT NULL,
 aqi_origin STRING NOT NULL, spatial_representation STRING NOT NULL, temporal_support STRING NOT NULL,
 applicability_profile STRING NOT NULL, active_from DATE, active_until DATE, metadata_json STRING NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/silver/series' TBLPROPERTIES ('format-version'='2');
CREATE TABLE IF NOT EXISTS nessie.aq_silver.cams_grid (
 grid_id STRING NOT NULL, latitudes ARRAY<DOUBLE> NOT NULL, longitudes ARRAY<DOUBLE> NOT NULL,
 ni INT NOT NULL, nj INT NOT NULL, di DOUBLE NOT NULL, dj DOUBLE NOT NULL,
 metadata_json STRING NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/silver/cams_grid' TBLPROPERTIES ('format-version'='2');
CREATE TABLE IF NOT EXISTS nessie.aq_silver.cams_cube (
 grid_id STRING NOT NULL, valid_time_utc TIMESTAMP NOT NULL, metric STRING NOT NULL,
 values ARRAY<FLOAT> NOT NULL, unit STRING NOT NULL, vertical_support STRING NOT NULL,
 source_file_id STRING NOT NULL, batch_id STRING NOT NULL, conversion_json STRING NOT NULL
) USING iceberg PARTITIONED BY (months(valid_time_utc)) LOCATION 's3a://lakehouse/silver/cams_cube'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');
CREATE TABLE IF NOT EXISTS nessie.aq_silver.observation (
 observation_id STRING NOT NULL, series_id STRING NOT NULL, metric STRING NOT NULL,
 time_start_utc TIMESTAMP NOT NULL, local_date DATE NOT NULL, granularity STRING NOT NULL,
 observed_at_utc TIMESTAMP, scheduled_at_utc TIMESTAMP, collected_at_utc TIMESTAMP,
 value DOUBLE, unit STRING, native_value DOUBLE, native_unit STRING, quality_status STRING NOT NULL,
 missing_reason STRING, source_file_id STRING NOT NULL, source_record STRING NOT NULL,
 run_id STRING, revision_id STRING NOT NULL, lineage_json STRING NOT NULL
) USING iceberg PARTITIONED BY (months(time_start_utc)) LOCATION 's3a://lakehouse/silver/observation'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');
CREATE TABLE IF NOT EXISTS nessie.aq_silver.emission (
 record_id STRING NOT NULL, dataset_id STRING NOT NULL, aggregation_level STRING NOT NULL,
 source_id STRING, source_type STRING, sector STRING, subsector STRING, gas STRING NOT NULL,
 period_start DATE NOT NULL, period_end DATE NOT NULL, period_status STRING NOT NULL,
 quantity DOUBLE, unit STRING, unit_status STRING NOT NULL, latitude DOUBLE, longitude DOUBLE,
 source_file_id STRING NOT NULL, source_record STRING NOT NULL, batch_id STRING NOT NULL
) USING iceberg PARTITIONED BY (years(period_start)) LOCATION 's3a://lakehouse/silver/emission'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');
CREATE TABLE IF NOT EXISTS nessie.aq_silver.spatial_weight (
 cache_id STRING NOT NULL, grid_id STRING NOT NULL, geography_id STRING NOT NULL,
 province_id STRING NOT NULL, point_index INT NOT NULL, weight DOUBLE NOT NULL,
 algorithm_version STRING NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/silver/spatial_weight' TBLPROPERTIES ('format-version'='2');
CREATE TABLE IF NOT EXISTS nessie.aq_silver.change_event (
 event_id STRING NOT NULL, dataset_id STRING NOT NULL, observation_id STRING NOT NULL,
 old_slot_utc TIMESTAMP, new_slot_utc TIMESTAMP, operation STRING NOT NULL,
 revision_id STRING NOT NULL, batch_id STRING NOT NULL, metadata_json STRING NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/silver/change_event' TBLPROPERTIES ('format-version'='2');
CREATE TABLE IF NOT EXISTS nessie.aq_gold.fact_aqi_hourly (
 series_id STRING NOT NULL, hour_start_utc TIMESTAMP NOT NULL, value DOUBLE,
 quality_status STRING NOT NULL, missing_reason STRING, policy_version STRING NOT NULL,
 lineage_json STRING NOT NULL
) USING iceberg PARTITIONED BY (months(hour_start_utc)) LOCATION 's3a://lakehouse/gold/fact_aqi_hourly'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');
CREATE TABLE IF NOT EXISTS nessie.aq_gold.fact_aqi_daily (
 series_id STRING NOT NULL, local_date DATE NOT NULL, value DOUBLE, value_kind STRING NOT NULL,
 sum_hourly_aqi DOUBLE, valid_hours INT, expected_hours INT, coverage_ratio DOUBLE, coverage_kind STRING,
 is_eligible BOOLEAN NOT NULL, quality_status STRING NOT NULL, missing_reason STRING,
 policy_version STRING NOT NULL, lineage_json STRING NOT NULL
) USING iceberg PARTITIONED BY (months(local_date)) LOCATION 's3a://lakehouse/gold/fact_aqi_daily'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');
CREATE TABLE IF NOT EXISTS nessie.aq_gold.fact_aqi_period (
 series_id STRING NOT NULL, period_grain STRING NOT NULL, period_start DATE NOT NULL,
 period_end DATE NOT NULL, sum_daily_aqi DOUBLE NOT NULL, valid_days INT NOT NULL,
 expected_days INT NOT NULL, coverage_ratio DOUBLE NOT NULL, value DOUBLE,
 minimum_daily_aqi DOUBLE, maximum_daily_aqi DOUBLE, quality_status STRING NOT NULL,
 policy_version STRING NOT NULL, lineage_json STRING NOT NULL
) USING iceberg PARTITIONED BY (years(period_start)) LOCATION 's3a://lakehouse/gold/fact_aqi_period'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');
CREATE TABLE IF NOT EXISTS nessie.aq_gold.stg_metric_period (
 series_id STRING NOT NULL, metric STRING NOT NULL, granularity STRING NOT NULL,
 period_start_utc TIMESTAMP NOT NULL, period_end_utc TIMESTAMP NOT NULL,
 value DOUBLE, unit STRING NOT NULL, sum_value DOUBLE, valid_samples INT NOT NULL,
 expected_samples INT NOT NULL, minimum DOUBLE, maximum DOUBLE, quality_status STRING NOT NULL,
 aggregation_policy STRING NOT NULL, lineage_json STRING NOT NULL
) USING iceberg PARTITIONED BY (months(period_start_utc)) LOCATION 's3a://lakehouse/gold/stg_metric_period'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');
CREATE TABLE IF NOT EXISTS nessie.aq_gold.publication (
 publication_id STRING NOT NULL, parent_id STRING, operation STRING NOT NULL,
 snapshots_json STRING NOT NULL, inputs_json STRING NOT NULL, policies_json STRING NOT NULL,
 validation_json STRING NOT NULL, published_at TIMESTAMP NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/gold/publication' TBLPROPERTIES ('format-version'='2');
CREATE TABLE IF NOT EXISTS nessie.aq_gold.current (
 channel STRING NOT NULL, publication_id STRING NOT NULL, snapshots_json STRING NOT NULL,
 published_at TIMESTAMP NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/gold/current' TBLPROPERTIES ('format-version'='2');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.dim_source (
 source_id STRING NOT NULL, dataset_id STRING NOT NULL, source_system STRING NOT NULL, dataset_version STRING, source_type STRING NOT NULL, collection_method STRING NOT NULL, temporal_resolution STRING NOT NULL, data_origin STRING NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/gold/dim_source'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.dim_location (
 location_id STRING NOT NULL, location_type STRING NOT NULL, province_id STRING, source_location_id STRING, latitude DOUBLE, longitude DOUBLE, display_name STRING NOT NULL, geographic_mapping_status STRING NOT NULL, spatial_representation STRING NOT NULL, valid_from DATE, valid_until DATE, metadata_json STRING NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/gold/dim_location'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.dim_admin_unit (
 admin_unit_id STRING NOT NULL, admin_code STRING NOT NULL, admin_name STRING NOT NULL, admin_level STRING NOT NULL, parent_admin_unit_id STRING, boundary_version STRING NOT NULL, valid_from DATE, valid_until DATE
) USING iceberg LOCATION 's3a://lakehouse/gold/dim_admin_unit'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.dim_boundary (
 boundary_id STRING NOT NULL, admin_unit_id STRING NOT NULL, geography_id STRING NOT NULL, province_id STRING NOT NULL, component_id STRING NOT NULL, name STRING NOT NULL, component_kind STRING NOT NULL, boundary_wkb BINARY NOT NULL, boundary_sha256 STRING NOT NULL, source_file_id STRING NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/gold/dim_boundary'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.dim_aqi_method (
 method_id STRING NOT NULL, method_name STRING NOT NULL, method_version STRING NOT NULL, aqi_origin STRING NOT NULL, applicability_profile STRING NOT NULL, calculation_policy STRING NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/gold/dim_aqi_method'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.dim_series (
 series_id STRING NOT NULL, source_id STRING NOT NULL, location_id STRING NOT NULL, location_grain STRING NOT NULL, spatial_representation STRING NOT NULL, method_id STRING NOT NULL, applicability_profile STRING NOT NULL, temporal_support STRING NOT NULL, active_from DATE, active_until DATE
) USING iceberg LOCATION 's3a://lakehouse/gold/dim_series'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.dim_metric (
 metric_id STRING NOT NULL, metric_code STRING NOT NULL, metric_name STRING NOT NULL, metric_category STRING NOT NULL, canonical_unit STRING, value_kind STRING NOT NULL, temporal_aggregation_policy STRING NOT NULL, unit_verification_status STRING NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/gold/dim_metric'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.dim_date (
 local_date DATE NOT NULL, date_id INT NOT NULL, day INT NOT NULL, month INT NOT NULL, quarter INT NOT NULL, year INT NOT NULL, days_in_month INT NOT NULL, is_leap_year BOOLEAN NOT NULL
) USING iceberg LOCATION 's3a://lakehouse/gold/dim_date'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.fact_emission (
 record_id STRING NOT NULL, dataset_source_id STRING NOT NULL, metric_id STRING NOT NULL, dataset_id STRING NOT NULL, aggregation_level STRING NOT NULL, source_id STRING, source_type STRING, sector STRING, subsector STRING, gas STRING NOT NULL, period_start DATE NOT NULL, period_end DATE NOT NULL, period_status STRING NOT NULL, quantity DOUBLE, unit STRING, unit_status STRING NOT NULL, latitude DOUBLE, longitude DOUBLE, source_file_id STRING NOT NULL, source_record STRING NOT NULL, batch_id STRING NOT NULL
) USING iceberg PARTITIONED BY (years(period_start)) LOCATION 's3a://lakehouse/gold/fact_emission'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.fact_data_quality (
 series_id STRING NOT NULL, local_date DATE NOT NULL, expected_observations INT, valid_observations INT, coverage_ratio DOUBLE, coverage_kind STRING NOT NULL, is_eligible BOOLEAN NOT NULL, quality_status STRING NOT NULL, missing_reason STRING, policy_version STRING NOT NULL
) USING iceberg PARTITIONED BY (months(local_date)) LOCATION 's3a://lakehouse/gold/fact_data_quality'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.fact_regulatory_exceedance (
 series_id STRING NOT NULL, metric_id STRING NOT NULL, local_date DATE NOT NULL, standard_version STRING NOT NULL, averaging_window STRING NOT NULL, evaluated_concentration DOUBLE, threshold DOUBLE, exceedance BOOLEAN, duration_hours DOUBLE, coverage_ratio DOUBLE, quality_status STRING NOT NULL, missing_reason STRING NOT NULL, evaluation_kind STRING NOT NULL
) USING iceberg PARTITIONED BY (months(local_date)) LOCATION 's3a://lakehouse/gold/fact_regulatory_exceedance'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.fact_pollutant_measurement (
 series_id STRING NOT NULL, metric_id STRING NOT NULL, metric STRING NOT NULL, granularity STRING NOT NULL, period_start_utc TIMESTAMP NOT NULL, period_end_utc TIMESTAMP NOT NULL, value DOUBLE, unit STRING NOT NULL, sum_value DOUBLE, valid_samples INT NOT NULL, expected_samples INT NOT NULL, minimum DOUBLE, maximum DOUBLE, quality_status STRING NOT NULL, aggregation_policy STRING NOT NULL, temporal_support STRING NOT NULL, native_value DOUBLE, native_unit STRING, unit_verification_status STRING NOT NULL, lineage_json STRING NOT NULL
) USING iceberg PARTITIONED BY (months(period_start_utc),granularity) LOCATION 's3a://lakehouse/gold/fact_pollutant_measurement'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.fact_environmental_measurement (
 series_id STRING NOT NULL, metric_id STRING NOT NULL, metric STRING NOT NULL, granularity STRING NOT NULL, period_start_utc TIMESTAMP NOT NULL, period_end_utc TIMESTAMP NOT NULL, value DOUBLE, unit STRING NOT NULL, sum_value DOUBLE, valid_samples INT NOT NULL, expected_samples INT NOT NULL, minimum DOUBLE, maximum DOUBLE, quality_status STRING NOT NULL, aggregation_policy STRING NOT NULL, temporal_support STRING NOT NULL, native_value DOUBLE, native_unit STRING, unit_verification_status STRING NOT NULL, lineage_json STRING NOT NULL
) USING iceberg PARTITIONED BY (months(period_start_utc),granularity) LOCATION 's3a://lakehouse/gold/fact_environmental_measurement'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');

CREATE TABLE IF NOT EXISTS nessie.aq_gold.fact_pollutant_iaqi (
 series_id STRING NOT NULL, metric_id STRING NOT NULL, metric STRING NOT NULL, granularity STRING NOT NULL, period_start_utc TIMESTAMP NOT NULL, period_end_utc TIMESTAMP NOT NULL, value DOUBLE, unit STRING NOT NULL, sum_value DOUBLE, valid_samples INT NOT NULL, expected_samples INT NOT NULL, minimum DOUBLE, maximum DOUBLE, quality_status STRING NOT NULL, aggregation_policy STRING NOT NULL, temporal_support STRING NOT NULL, native_value DOUBLE, native_unit STRING, unit_verification_status STRING NOT NULL, lineage_json STRING NOT NULL
) USING iceberg PARTITIONED BY (months(period_start_utc),granularity) LOCATION 's3a://lakehouse/gold/fact_pollutant_iaqi'
TBLPROPERTIES ('format-version'='2','write.parquet.compression-codec'='zstd');
