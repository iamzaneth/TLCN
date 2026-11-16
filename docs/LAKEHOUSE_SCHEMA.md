# Schema lakehouse

Schema được tạo từ [DDL Silver nguồn](../spark/jobs/silver/legacy_silver.sql),
[DDL chuẩn hóa và Gold](../spark/jobs/lakehouse/schema.sql) và khóa trong
[core.py](../spark/jobs/lakehouse/core.py). Tạo lại bằng:

```bash
python3 scripts/document_gold_schema.py
```

## Tầng lưu trữ và catalog

| Tầng | Spark | Trino | Nội dung |
| --- | --- | --- | --- |
| Landing | File host `data/landing/` | Không áp dụng | GRIB, CSV, JSON nguồn |
| Bronze | `s3a://lakehouse/bronze/` | Không có bảng Iceberg riêng | Byte nguồn bất biến, sidecar và manifest |
| Silver nguồn | `nessie.silver` | `iceberg.silver` | 28 bảng nguồn, run và provenance |
| Silver chuẩn hóa | `nessie.aq_silver` | `iceberg.aq_silver` | 10 bảng đầu vào chung cho Gold |
| Gold | `nessie.aq_gold` | `iceberg.aq_gold` | 8 dimension, 9 fact, 1 stage nội bộ và 2 bảng publication |

Có 58 khai báo bảng Iceberg trong hai DDL. Bootstrap tạo/kiểm tra 30 bảng
`aq_silver`/`aq_gold`; các job nguồn khởi tạo schema `silver` khi ingest.
Publication ghim 28 snapshot dữ liệu (10 Silver chuẩn hóa + 18 Gold),
không tính `publication`/`current`; các snapshot Silver nguồn dùng bởi build
được ghi riêng trong input/build contract. `nessie.gold` cũ không phải namespace
phục vụ lịch sử hiện tại.

Khóa trong tài liệu là khóa logic do ETL/MERGE/validation kiểm soát; Iceberg
không áp đặt PRIMARY KEY/FOREIGN KEY. Trạng thái bảng đang có được kiểm tra
bởi bootstrap và audit schema của job; DDL không tự migrate mọi bảng cũ.
UTC dùng cho slot/instant chuẩn hóa; `local_date` là ngày Asia/Ho_Chi_Minh.
Silver nguồn dùng session timezone Asia/Ho_Chi_Minh.

## Bronze: cấu trúc archive

Job lưu bản gốc và tạo mirror tương thích Silver nguồn tại
`s3a://lakehouse/bronze/legacy/<source>/<dataset>/batch_id=<id>/`:

- `files/`: file nguồn được xác minh SHA-256 và kích thước.
- `_file_metadata/`: Parquet gồm source_file, relative_file, source, dataset,
  file_format, file_size, file_sha256, modification_time, ingestion_timestamp,
  ingestion_date, batch_id, bronze_object. `modification_time` có thể NULL.
- `_ingestion_manifest/`: JSON gồm schema_version, source, dataset, batch_id,
  ingestion_date, ingestion_timestamp, file_count, total_bytes,
  input_fingerprint, landing_root, bronze_path. `landing_root` có thể NULL.

Retry không ghi đè mirror dở; có thể tạo prefix `attempt=<id>` mới.
Định nghĩa sidecar nằm trong [legacy_ingest.py](../spark/jobs/lakehouse/legacy_ingest.py).

## Quan hệ phân tích

```mermaid
erDiagram
    dim_source ||--o{ dim_series : source_id
    dim_location ||--o{ dim_series : location_id
    dim_aqi_method ||--o{ dim_series : method_id
    dim_admin_unit ||--o{ dim_boundary : admin_unit_id
    dim_series ||--o{ fact_aqi_hourly : series_id
    dim_series ||--o{ fact_aqi_daily : series_id
    dim_series ||--o{ fact_aqi_period : series_id
    dim_date ||--o{ fact_aqi_daily : local_date
    dim_series ||--o{ fact_pollutant_measurement : series_id
    dim_metric ||--o{ fact_pollutant_measurement : metric_id
    dim_series ||--o{ fact_environmental_measurement : series_id
    dim_metric ||--o{ fact_environmental_measurement : metric_id
    dim_series ||--o{ fact_pollutant_iaqi : series_id
    dim_metric ||--o{ fact_pollutant_iaqi : metric_id
    dim_source ||--o{ fact_emission : dataset_source_id
    dim_metric ||--o{ fact_emission : metric_id
    dim_series ||--o{ fact_data_quality : series_id
    dim_series ||--o{ fact_regulatory_exceedance : series_id
    dim_metric ||--o{ fact_regulatory_exceedance : metric_id
```

AQI tổng, IAQI thành phần, nồng độ và phát thải có bảng/metric riêng.
`stg_metric_period` là stage cho projection; backend đọc mô hình dim/fact
qua publication. [Mô tả dữ liệu](DATA.md) giải thích các định danh và đơn vị;
[luồng xử lý](PIPELINE.md) mô tả publication và đọc snapshot.

## Silver nguồn — nessie.silver

| Bảng | Số cột |
| --- | --- |
| `nessie.silver.dataset` | 10 |
| `nessie.silver.ingestion_run` | 21 |
| `nessie.silver.data_quality_issue` | 15 |
| `nessie.silver.variable` | 12 |
| `nessie.silver.admin_unit` | 18 |
| `nessie.silver.admin_unit_source` | 11 |
| `nessie.silver.admin_boundary` | 18 |
| `nessie.silver.cams_grid` | 15 |
| `nessie.silver.cams_grid_point` | 6 |
| `nessie.silver.cams_cube_source` | 14 |
| `nessie.silver.cams_cube` | 26 |
| `nessie.silver.cams_cube_standard_source` | 17 |
| `nessie.silver.cams_message_metadata` | 7 |
| `nessie.silver.cams_cube_standard` | 26 |
| `nessie.silver.waqi_station` | 17 |
| `nessie.silver.waqi_station_source` | 12 |
| `nessie.silver.waqi_station_variable` | 9 |
| `nessie.silver.waqi_daily_observation` | 12 |
| `nessie.silver.waqi_hourly_observation` | 13 |
| `nessie.silver.waqi_hourly_measurement` | 11 |
| `nessie.silver.emission_aggregate` | 18 |
| `nessie.silver.emission_source` | 20 |
| `nessie.silver.emission_source_observation` | 16 |
| `nessie.silver.province_air_quality_location` | 16 |
| `nessie.silver.province_air_quality_hourly_observation` | 14 |
| `nessie.silver.province_air_quality_hourly_measurement` | 12 |
| `nessie.silver.provider_revision` | 24 |
| `nessie.silver.provider_scope` | 9 |

### nessie.silver.dataset

Đăng ký dataset và phiên bản nguồn.

- Khóa logic: `dataset_id; định danh tự nhiên: source_system, dataset_name, source_version`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| dataset_id | STRING | không |
| dataset_name | STRING | không |
| source_system | STRING | không |
| source_version | STRING | có |
| source_uri | STRING | có |
| landing_path | STRING | có |
| license_name | STRING | có |
| retrieved_at | TIMESTAMP | có |
| registered_at | TIMESTAMP | không |
| description | STRING | có |

### nessie.silver.ingestion_run

Trạng thái, fingerprint và số lượng bản ghi của từng lần ingest/retry.

- Khóa logic: `run_id; lần thử: logical_run_id, attempt_number`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| run_id | STRING | không |
| logical_run_id | STRING | không |
| attempt_number | INT | không |
| dataset_id | STRING | không |
| bronze_batch_id | STRING | không |
| bronze_ingestion_date | DATE | không |
| bronze_path | STRING | không |
| input_fingerprint | STRING | không |
| pipeline_name | STRING | không |
| pipeline_version | STRING | không |
| started_at | TIMESTAMP | không |
| finished_at | TIMESTAMP | có |
| input_file_count | BIGINT | có |
| input_rows | BIGINT | có |
| output_rows | BIGINT | có |
| duplicate_rows | BIGINT | có |
| invalid_rows | BIGINT | có |
| quarantined_rows | BIGINT | có |
| status | STRING | không |
| error_message | STRING | có |
| created_at | TIMESTAMP | không |

### nessie.silver.data_quality_issue

Lỗi chất lượng đến mức dòng hoặc trường, kèm chứng cứ gốc.

- Khóa logic: `issue_id`.
- Partition: `day(detected_at)`.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| issue_id | STRING | không |
| ingestion_run_id | STRING | không |
| dataset_id | STRING | không |
| detected_at | TIMESTAMP | không |
| source_file | STRING | có |
| source_record_locator | STRING | có |
| record_key | STRING | có |
| column_name | STRING | có |
| rule_id | STRING | không |
| issue_type | STRING | không |
| severity | STRING | không |
| description | STRING | có |
| original_value | STRING | có |
| normalized_value | STRING | có |
| raw_record_json | STRING | có |

### nessie.silver.variable

Danh mục biến; phân biệt AQI, nồng độ, thời tiết và phát thải.

- Khóa logic: `variable_id; định danh tự nhiên: source_system, source_variable, measurement_kind`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| variable_id | STRING | không |
| source_system | STRING | không |
| source_variable | STRING | không |
| canonical_name | STRING | không |
| variable_type | STRING | không |
| measurement_kind | STRING | không |
| native_unit | STRING | có |
| standard_unit | STRING | có |
| param_id | INT | có |
| short_name | STRING | có |
| description | STRING | có |
| created_at | TIMESTAMP | không |

### nessie.silver.admin_unit

Đơn vị hành chính có phiên bản và hiệu lực.

- Khóa logic: `admin_unit_version_id`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| admin_unit_version_id | STRING | không |
| admin_code | STRING | không |
| parent_admin_unit_version_id | STRING | có |
| parent_code | STRING | có |
| admin_level | INT | không |
| unit_type | STRING | không |
| name_vi | STRING | không |
| name_en | STRING | có |
| full_name_vi | STRING | có |
| full_name_en | STRING | có |
| slug | STRING | có |
| postal_codes | ARRAY<STRING> | có |
| snapshot_date | DATE | không |
| valid_from | DATE | có |
| valid_to | DATE | có |
| is_current | BOOLEAN | không |
| created_by_run_id | STRING | không |
| created_at | TIMESTAMP | không |

### nessie.silver.admin_unit_source

Ánh xạ đơn vị hành chính về bản ghi nguồn.

- Khóa logic: `admin_unit_version_id, dataset_id, source_admin_code, source_record_locator`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| admin_unit_version_id | STRING | không |
| dataset_id | STRING | không |
| source_admin_code | STRING | không |
| source_record_locator | STRING | không |
| source_version | STRING | có |
| source_snapshot_date | DATE | có |
| source_file | STRING | không |
| source_file_sha256 | STRING | không |
| ingestion_run_id | STRING | không |
| is_preferred_source | BOOLEAN | không |
| loaded_at | TIMESTAMP | không |

### nessie.silver.admin_boundary

Ranh giới hành chính WKB và provenance.

- Khóa logic: `boundary_id`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| boundary_id | STRING | không |
| admin_unit_version_id | STRING | không |
| admin_code | STRING | không |
| boundary_wkb | BINARY | không |
| geometry_type | STRING | không |
| area_km2 | DOUBLE | có |
| bbox_min_lon | DOUBLE | có |
| bbox_min_lat | DOUBLE | có |
| bbox_max_lon | DOUBLE | có |
| bbox_max_lat | DOUBLE | có |
| srid | INT | không |
| dataset_id | STRING | không |
| source_file | STRING | không |
| source_file_sha256 | STRING | không |
| source_geometry_index | INT | có |
| ingestion_run_id | STRING | không |
| snapshot_date | DATE | không |
| loaded_at | TIMESTAMP | không |

### nessie.silver.cams_grid

Định nghĩa lưới GRIB.

- Khóa logic: `grid_id`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| grid_id | STRING | không |
| md5_grid_section | STRING | không |
| grid_type | STRING | không |
| row_count | INT | không |
| column_count | INT | không |
| latitude_increment | DOUBLE | có |
| longitude_increment | DOUBLE | có |
| bbox_min_lon | DOUBLE | có |
| bbox_min_lat | DOUBLE | có |
| bbox_max_lon | DOUBLE | có |
| bbox_max_lat | DOUBLE | có |
| srid | INT | không |
| dataset_id | STRING | không |
| ingestion_run_id | STRING | không |
| created_at | TIMESTAMP | không |

### nessie.silver.cams_grid_point

Chỉ số điểm, hàng/cột và tọa độ trên lưới.

- Khóa logic: `grid_id, grid_point_id`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| grid_id | STRING | không |
| grid_point_id | BIGINT | không |
| row_index | INT | không |
| column_index | INT | không |
| latitude | DOUBLE | không |
| longitude | DOUBLE | không |

### nessie.silver.cams_cube_source

File nguồn, đơn vị và thông tin chuyển đổi cho từng biến CAMS.

- Khóa logic: `dataset_id, bronze_batch_id, column_name`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| dataset_id | STRING | không |
| bronze_batch_id | STRING | không |
| column_name | STRING | không |
| variable_id | STRING | không |
| param_id | INT | không |
| short_name | STRING | không |
| native_unit | STRING | không |
| standard_unit | STRING | có |
| standard_scale | DOUBLE | có |
| standard_offset | DOUBLE | có |
| source_file | STRING | không |
| source_file_sha256 | STRING | không |
| ingestion_run_id | STRING | không |
| loaded_at | TIMESTAMP | không |

### nessie.silver.cams_cube

Cube CAMS dạng rộng: một thời điểm/lưới, 20 mảng giá trị gốc.

- Khóa logic: `dataset_id, valid_time, grid_id`.
- Partition: `year(valid_time)`.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| dataset_id | STRING | không |
| valid_time | TIMESTAMP | không |
| grid_id | STRING | không |
| aod550 | ARRAY<FLOAT> | không |
| co | ARRAY<FLOAT> | không |
| co_column | ARRAY<FLOAT> | không |
| d2m | ARRAY<FLOAT> | không |
| mslp | ARRAY<FLOAT> | không |
| no2 | ARRAY<FLOAT> | không |
| no2_column | ARRAY<FLOAT> | không |
| o3 | ARRAY<FLOAT> | không |
| o3_column | ARRAY<FLOAT> | không |
| pm10 | ARRAY<FLOAT> | không |
| pm1 | ARRAY<FLOAT> | không |
| pm2p5 | ARRAY<FLOAT> | không |
| q_model | ARRAY<FLOAT> | không |
| so2 | ARRAY<FLOAT> | không |
| so2_column | ARRAY<FLOAT> | không |
| sp | ARRAY<FLOAT> | không |
| t2m | ARRAY<FLOAT> | không |
| t_model | ARRAY<FLOAT> | không |
| u10 | ARRAY<FLOAT> | không |
| v10 | ARRAY<FLOAT> | không |
| bronze_batch_id | STRING | không |
| ingestion_run_id | STRING | không |
| loaded_at | TIMESTAMP | không |

### nessie.silver.cams_cube_standard_source

Lineage và quy tắc chuyển đổi cube chuẩn hóa.

- Khóa logic: `dataset_id, bronze_batch_id, column_name`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| dataset_id | STRING | không |
| bronze_batch_id | STRING | không |
| column_name | STRING | không |
| variable_id | STRING | không |
| param_id | INT | không |
| short_name | STRING | không |
| native_unit | STRING | không |
| standard_unit | STRING | có |
| standard_scale | DOUBLE | có |
| standard_offset | DOUBLE | có |
| source_file | STRING | không |
| source_file_sha256 | STRING | không |
| ingestion_run_id | STRING | không |
| loaded_at | TIMESTAMP | không |
| conversion_method | STRING | không |
| conversion_metadata | STRING | không |
| quality_status | STRING | không |

### nessie.silver.cams_message_metadata

Metadata từng message GRIB, gồm hướng vector gió.

- Khóa logic: `dataset_id, valid_time, grid_id, column_name`.
- Partition: `year(valid_time)`.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| dataset_id | STRING | không |
| valid_time | TIMESTAMP | không |
| grid_id | STRING | không |
| column_name | STRING | không |
| bronze_batch_id | STRING | không |
| ingestion_run_id | STRING | không |
| metadata_json | STRING | không |

### nessie.silver.cams_cube_standard

Cube rộng sau chuyển đổi đơn vị.

- Khóa logic: `dataset_id, valid_time, grid_id`.
- Partition: `year(valid_time)`.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| dataset_id | STRING | không |
| valid_time | TIMESTAMP | không |
| grid_id | STRING | không |
| aod550 | ARRAY<FLOAT> | không |
| co | ARRAY<FLOAT> | không |
| co_column | ARRAY<FLOAT> | không |
| d2m | ARRAY<FLOAT> | không |
| mslp | ARRAY<FLOAT> | không |
| no2 | ARRAY<FLOAT> | không |
| no2_column | ARRAY<FLOAT> | không |
| o3 | ARRAY<FLOAT> | không |
| o3_column | ARRAY<FLOAT> | không |
| pm10 | ARRAY<FLOAT> | không |
| pm1 | ARRAY<FLOAT> | không |
| pm2p5 | ARRAY<FLOAT> | không |
| q_model | ARRAY<FLOAT> | không |
| so2 | ARRAY<FLOAT> | không |
| so2_column | ARRAY<FLOAT> | không |
| sp | ARRAY<FLOAT> | không |
| t2m | ARRAY<FLOAT> | không |
| t_model | ARRAY<FLOAT> | không |
| u10 | ARRAY<FLOAT> | không |
| v10 | ARRAY<FLOAT> | không |
| bronze_batch_id | STRING | không |
| ingestion_run_id | STRING | không |
| loaded_at | TIMESTAMP | không |

### nessie.silver.waqi_station

Danh mục trạm WAQI.

- Khóa logic: `station_id`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| station_id | STRING | không |
| station_name | STRING | không |
| location_label | STRING | không |
| admin_unit_version_id | STRING | có |
| admin_code | STRING | có |
| latitude | DOUBLE | có |
| longitude | DOUBLE | có |
| timezone | STRING | có |
| metadata_status | STRING | không |
| admin_match_method | STRING | có |
| admin_match_confidence | DOUBLE | có |
| first_seen_date | DATE | có |
| last_seen_date | DATE | có |
| created_by_run_id | STRING | không |
| updated_by_run_id | STRING | không |
| created_at | TIMESTAMP | không |
| updated_at | TIMESTAMP | không |

### nessie.silver.waqi_station_source

Ánh xạ tên/ID trạm nguồn về trạm chuẩn.

- Khóa logic: `dataset_id, source_station_key`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| dataset_id | STRING | không |
| source_station_key | STRING | không |
| station_id | STRING | không |
| source_station_id | STRING | có |
| source_station_name | STRING | có |
| source_location_label | STRING | có |
| source_file | STRING | không |
| source_file_sha256 | STRING | không |
| ingestion_run_id | STRING | không |
| first_seen_date | DATE | có |
| last_seen_date | DATE | có |
| loaded_at | TIMESTAMP | không |

### nessie.silver.waqi_station_variable

Biến có sẵn theo trạm/dataset.

- Khóa logic: `dataset_id, station_id, variable_id`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| dataset_id | STRING | không |
| station_id | STRING | không |
| variable_id | STRING | không |
| source_column_name | STRING | không |
| is_available | BOOLEAN | không |
| first_observation_date | DATE | có |
| last_observation_date | DATE | có |
| last_seen_run_id | STRING | không |
| updated_at | TIMESTAMP | không |

### nessie.silver.waqi_daily_observation

AQI thành phần theo trạm, ngày và biến từ CSV lịch sử.

- Khóa logic: `dataset_id, station_id, observation_date, variable_id`.
- Partition: `year(observation_date)`.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| dataset_id | STRING | không |
| station_id | STRING | không |
| observation_date | DATE | không |
| variable_id | STRING | không |
| aqi_value | INT | có |
| missing_reason | STRING | có |
| qc_flag | STRING | không |
| source_file | STRING | không |
| source_file_sha256 | STRING | không |
| source_record_locator | STRING | có |
| ingestion_run_id | STRING | không |
| loaded_at | TIMESTAMP | không |

### nessie.silver.waqi_hourly_observation

Quan trắc WAQI theo thời điểm thực, gồm overall AQI nếu có.

- Khóa logic: `dataset_id, station_id, observation_time_utc`.
- Partition: `month(observation_time_utc)`.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| observation_id | STRING | không |
| dataset_id | STRING | không |
| station_id | STRING | không |
| observation_time_utc | TIMESTAMP | không |
| overall_aqi | INT | có |
| dominant_pollutant_variable_id | STRING | có |
| source_timezone | STRING | có |
| collected_at_utc | TIMESTAMP | không |
| qc_flag | STRING | không |
| source_file | STRING | không |
| source_file_sha256 | STRING | không |
| ingestion_run_id | STRING | không |
| loaded_at | TIMESTAMP | không |

### nessie.silver.waqi_hourly_measurement

Các thành phần ô nhiễm/thời tiết của quan trắc WAQI.

- Khóa logic: `dataset_id, station_id, observation_time_utc, variable_id`.
- Partition: `month(observation_time_utc)`.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| observation_id | STRING | không |
| dataset_id | STRING | không |
| station_id | STRING | không |
| observation_time_utc | TIMESTAMP | không |
| variable_id | STRING | không |
| value_native | DOUBLE | có |
| value_standard | DOUBLE | có |
| missing_reason | STRING | có |
| qc_flag | STRING | không |
| ingestion_run_id | STRING | không |
| loaded_at | TIMESTAMP | không |

### nessie.silver.emission_aggregate

Phát thải Climate TRACE theo cấp tổng/ngành/phân ngành.

- Khóa logic: `aggregate_id`.
- Partition: `year(period_start)`.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| aggregate_id | STRING | không |
| dataset_id | STRING | không |
| country_code | STRING | không |
| period_type | STRING | không |
| period_start | DATE | không |
| period_end | DATE | không |
| period_status | STRING | không |
| aggregation_level | STRING | không |
| sector | STRING | có |
| subsector | STRING | có |
| variable_id | STRING | không |
| emission_quantity_native | DOUBLE | không |
| emission_quantity_standard | DOUBLE | có |
| source_file | STRING | không |
| source_file_sha256 | STRING | không |
| source_record_locator | STRING | có |
| ingestion_run_id | STRING | không |
| loaded_at | TIMESTAMP | không |

### nessie.silver.emission_source

Danh mục nguồn/cơ sở phát thải và vị trí.

- Khóa logic: `source_id`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| source_id | STRING | không |
| source_system | STRING | không |
| source_native_id | STRING | không |
| country_code | STRING | không |
| latitude | DOUBLE | có |
| longitude | DOUBLE | có |
| sector | STRING | không |
| subsector | STRING | không |
| source_type | STRING | không |
| asset_type | STRING | có |
| admin_unit_version_id | STRING | có |
| admin_code | STRING | có |
| dataset_id | STRING | không |
| first_seen_year | INT | có |
| last_seen_year | INT | có |
| source_file | STRING | không |
| source_file_sha256 | STRING | không |
| source_record_locator | STRING | có |
| last_seen_run_id | STRING | không |
| updated_at | TIMESTAMP | không |

### nessie.silver.emission_source_observation

Lượng phát thải theo nguồn, năm và biến.

- Khóa logic: `dataset_id, source_id, year_label, variable_id`.
- Partition: `year(period_start)`.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| dataset_id | STRING | không |
| source_id | STRING | không |
| year_label | INT | không |
| period_start | DATE | không |
| period_end | DATE | không |
| period_status | STRING | không |
| variable_id | STRING | không |
| emission_quantity_native | DOUBLE | không |
| emission_quantity_standard | DOUBLE | có |
| latitude | DOUBLE | có |
| longitude | DOUBLE | có |
| source_file | STRING | không |
| source_file_sha256 | STRING | không |
| source_record_locator | STRING | có |
| ingestion_run_id | STRING | không |
| loaded_at | TIMESTAMP | không |

### nessie.silver.province_air_quality_location

Thông tin mục tiêu lấy mẫu API Ninjas.

- Khóa logic: `dataset_id, source_location_id`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| dataset_id | STRING | không |
| proxy_location_id | STRING | không |
| source_location_id | STRING | không |
| location_key | STRING | không |
| admin_unit_version_id | STRING | không |
| admin_code | STRING | không |
| query_city | STRING | không |
| query_latitude | DOUBLE | không |
| query_longitude | DOUBLE | không |
| spatial_representation | STRING | không |
| mapping_method | STRING | không |
| mapping_confidence | DOUBLE | không |
| source_file | STRING | không |
| source_file_sha256 | STRING | không |
| ingestion_run_id | STRING | không |
| loaded_at | TIMESTAMP | không |

### nessie.silver.province_air_quality_hourly_observation

Tóm tắt AQI API Ninjas theo khung giờ thu thập.

- Khóa logic: `dataset_id, proxy_location_id, snapshot_hour_utc`.
- Partition: `month(snapshot_hour_utc)`.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| observation_id | STRING | không |
| dataset_id | STRING | không |
| proxy_location_id | STRING | không |
| admin_unit_version_id | STRING | không |
| snapshot_hour_utc | TIMESTAMP | không |
| collected_at_utc | TIMESTAMP | không |
| overall_aqi | INT | không |
| validation_status | STRING | không |
| qc_flag | STRING | không |
| source_collection_run_id | STRING | không |
| source_file | STRING | không |
| source_file_sha256 | STRING | không |
| ingestion_run_id | STRING | không |
| loaded_at | TIMESTAMP | không |

### nessie.silver.province_air_quality_hourly_measurement

Thành phần API Ninjas, giữ giá trị native/standard riêng.

- Khóa logic: `observation_id, variable_id`.
- Partition: `month(snapshot_hour_utc)`.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| observation_id | STRING | không |
| dataset_id | STRING | không |
| proxy_location_id | STRING | không |
| admin_unit_version_id | STRING | không |
| snapshot_hour_utc | TIMESTAMP | không |
| variable_id | STRING | không |
| value_native | DOUBLE | có |
| value_standard | DOUBLE | có |
| missing_reason | STRING | có |
| qc_flag | STRING | không |
| ingestion_run_id | STRING | không |
| loaded_at | TIMESTAMP | không |

### nessie.silver.provider_revision

Toàn bộ revision chuẩn hóa; Gold dùng để giải quyết supersession/conflict.

- Khóa logic: `ingestion_run_id, revision_id`.
- Partition: `month(time_start_utc)`.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| ingestion_run_id | STRING | không |
| bronze_batch_id | STRING | không |
| dataset_id | STRING | không |
| observation_id | STRING | không |
| revision_id | STRING | không |
| series_id | STRING | không |
| metric | STRING | không |
| time_start_utc | TIMESTAMP | không |
| local_date | DATE | không |
| granularity | STRING | không |
| observed_at_utc | TIMESTAMP | có |
| scheduled_at_utc | TIMESTAMP | không |
| collected_at_utc | TIMESTAMP | không |
| value | DOUBLE | có |
| unit | STRING | có |
| native_value | DOUBLE | có |
| native_unit | STRING | có |
| quality_status | STRING | không |
| missing_reason | STRING | có |
| source_file_id | STRING | không |
| source_record | STRING | không |
| run_id | STRING | không |
| supersedes_revision_id | STRING | có |
| lineage_json | STRING | không |

### nessie.silver.provider_scope

Inventory và chứng cứ đầy đủ cho một scope ingest provider.

- Khóa logic: `ingestion_run_id`.
- Partition: không phân vùng.
- Location: do catalog/warehouse quyết định.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| ingestion_run_id | STRING | không |
| bronze_batch_id | STRING | không |
| dataset_id | STRING | không |
| source_system | STRING | không |
| scope_start | DATE | không |
| scope_end | DATE | không |
| payload_json | STRING | không |
| revision_count | BIGINT | không |
| evidence_sha256 | STRING | không |

## Silver chuẩn hóa — nessie.aq_silver

| Bảng | Số cột |
| --- | --- |
| `nessie.aq_silver.input_file` | 8 |
| `nessie.aq_silver.geography` | 8 |
| `nessie.aq_silver.location` | 9 |
| `nessie.aq_silver.series` | 13 |
| `nessie.aq_silver.cams_grid` | 8 |
| `nessie.aq_silver.cams_cube` | 9 |
| `nessie.aq_silver.observation` | 20 |
| `nessie.aq_silver.emission` | 19 |
| `nessie.aq_silver.spatial_weight` | 7 |
| `nessie.aq_silver.change_event` | 9 |

### nessie.aq_silver.input_file

Định danh byte nguồn bằng SHA-256, kích thước và URI Bronze.

- Khóa logic: `file_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/silver/input_file`.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| file_id | STRING | không |
| dataset_id | STRING | không |
| source_path | STRING | không |
| sha256 | STRING | không |
| bytes | BIGINT | không |
| bronze_uri | STRING | không |
| batch_id | STRING | không |
| metadata_json | STRING | không |

### nessie.aq_silver.geography

Thành phần ranh giới tỉnh/đảo và file nguồn.

- Khóa logic: `geography_id, component_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/silver/geography`.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| geography_id | STRING | không |
| province_id | STRING | không |
| component_id | STRING | không |
| name | STRING | không |
| component_kind | STRING | không |
| boundary_wkb | BINARY | không |
| boundary_sha256 | STRING | không |
| source_file_id | STRING | không |

### nessie.aq_silver.location

Định danh tỉnh, trạm hoặc điểm yêu cầu provider.

- Khóa logic: `location_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/silver/location`.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| location_id | STRING | không |
| location_grain | STRING | không |
| name | STRING | không |
| province_id | STRING | có |
| latitude | DOUBLE | có |
| longitude | DOUBLE | có |
| mapping_status | STRING | không |
| spatial_representation | STRING | không |
| metadata_json | STRING | không |

### nessie.aq_silver.series

Chuỗi theo dataset, vị trí, phương pháp và applicability.

- Khóa logic: `series_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/silver/series`.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| series_id | STRING | không |
| dataset_id | STRING | không |
| source_system | STRING | không |
| location_id | STRING | không |
| location_grain | STRING | không |
| method_version | STRING | không |
| aqi_origin | STRING | không |
| spatial_representation | STRING | không |
| temporal_support | STRING | không |
| applicability_profile | STRING | không |
| active_from | DATE | có |
| active_until | DATE | có |
| metadata_json | STRING | không |

### nessie.aq_silver.cams_grid

Tọa độ lưới CAMS có thứ tự.

- Khóa logic: `grid_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/silver/cams_grid`.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| grid_id | STRING | không |
| latitudes | ARRAY<DOUBLE> | không |
| longitudes | ARRAY<DOUBLE> | không |
| ni | INT | không |
| nj | INT | không |
| di | DOUBLE | không |
| dj | DOUBLE | không |
| metadata_json | STRING | không |

### nessie.aq_silver.cams_cube

Cube dạng dài: một lưới, thời điểm UTC và metric; values là mảng FLOAT.

- Khóa logic: `grid_id, valid_time_utc, metric`.
- Partition: `months(valid_time_utc)`.
- Location: `s3a://lakehouse/silver/cams_cube`.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| grid_id | STRING | không |
| valid_time_utc | TIMESTAMP | không |
| metric | STRING | không |
| values | ARRAY<FLOAT> | không |
| unit | STRING | không |
| vertical_support | STRING | không |
| source_file_id | STRING | không |
| batch_id | STRING | không |
| conversion_json | STRING | không |

### nessie.aq_silver.observation

Quan trắc chuẩn hóa có revision, quality, native value và ba đồng hồ thời gian.

- Khóa logic: `observation_id`.
- Partition: `months(time_start_utc)`.
- Location: `s3a://lakehouse/silver/observation`.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| observation_id | STRING | không |
| series_id | STRING | không |
| metric | STRING | không |
| time_start_utc | TIMESTAMP | không |
| local_date | DATE | không |
| granularity | STRING | không |
| observed_at_utc | TIMESTAMP | có |
| scheduled_at_utc | TIMESTAMP | có |
| collected_at_utc | TIMESTAMP | có |
| value | DOUBLE | có |
| unit | STRING | có |
| native_value | DOUBLE | có |
| native_unit | STRING | có |
| quality_status | STRING | không |
| missing_reason | STRING | có |
| source_file_id | STRING | không |
| source_record | STRING | không |
| run_id | STRING | có |
| revision_id | STRING | không |
| lineage_json | STRING | không |

### nessie.aq_silver.emission

Bản ghi phát thải giữ gas, cấp tổng hợp, kỳ, đơn vị và lineage.

- Khóa logic: `record_id`.
- Partition: `years(period_start)`.
- Location: `s3a://lakehouse/silver/emission`.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| record_id | STRING | không |
| dataset_id | STRING | không |
| aggregation_level | STRING | không |
| source_id | STRING | có |
| source_type | STRING | có |
| sector | STRING | có |
| subsector | STRING | có |
| gas | STRING | không |
| period_start | DATE | không |
| period_end | DATE | không |
| period_status | STRING | không |
| quantity | DOUBLE | có |
| unit | STRING | có |
| unit_status | STRING | không |
| latitude | DOUBLE | có |
| longitude | DOUBLE | có |
| source_file_id | STRING | không |
| source_record | STRING | không |
| batch_id | STRING | không |

### nessie.aq_silver.spatial_weight

Trọng số điểm lưới theo geography và phiên bản thuật toán.

- Khóa logic: `cache_id, point_index`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/silver/spatial_weight`.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| cache_id | STRING | không |
| grid_id | STRING | không |
| geography_id | STRING | không |
| province_id | STRING | không |
| point_index | INT | không |
| weight | DOUBLE | không |
| algorithm_version | STRING | không |

### nessie.aq_silver.change_event

Chứng cứ thay đổi/revision và chuyển slot; không suy diễn hỗ trợ mọi loại correction.

- Khóa logic: `event_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/silver/change_event`.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| event_id | STRING | không |
| dataset_id | STRING | không |
| observation_id | STRING | không |
| old_slot_utc | TIMESTAMP | có |
| new_slot_utc | TIMESTAMP | có |
| operation | STRING | không |
| revision_id | STRING | không |
| batch_id | STRING | không |
| metadata_json | STRING | không |

## Gold — nessie.aq_gold

| Bảng | Số cột |
| --- | --- |
| `nessie.aq_gold.fact_aqi_hourly` | 7 |
| `nessie.aq_gold.fact_aqi_daily` | 14 |
| `nessie.aq_gold.fact_aqi_period` | 14 |
| `nessie.aq_gold.stg_metric_period` | 15 |
| `nessie.aq_gold.publication` | 8 |
| `nessie.aq_gold.current` | 4 |
| `nessie.aq_gold.dim_source` | 8 |
| `nessie.aq_gold.dim_location` | 12 |
| `nessie.aq_gold.dim_admin_unit` | 8 |
| `nessie.aq_gold.dim_boundary` | 10 |
| `nessie.aq_gold.dim_aqi_method` | 6 |
| `nessie.aq_gold.dim_series` | 10 |
| `nessie.aq_gold.dim_metric` | 8 |
| `nessie.aq_gold.dim_date` | 8 |
| `nessie.aq_gold.fact_emission` | 21 |
| `nessie.aq_gold.fact_data_quality` | 10 |
| `nessie.aq_gold.fact_regulatory_exceedance` | 13 |
| `nessie.aq_gold.fact_pollutant_measurement` | 20 |
| `nessie.aq_gold.fact_environmental_measurement` | 20 |
| `nessie.aq_gold.fact_pollutant_iaqi` | 20 |

### nessie.aq_gold.fact_aqi_hourly

Source-specific overall hourly AQI.

- Khóa logic: `series_id, hour_start_utc`.
- Partition: `months(hour_start_utc)`.
- Location: `s3a://lakehouse/gold/fact_aqi_hourly`.
- Grain: One series and UTC hour slot.
- Quan hệ: dim_series.series_id.
- Đầu vào: CAMS model; WAQI actual-hour selection; Ninjas scheduled slot.
- Sử dụng: Dashboard and hourly station/province charts.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| series_id | STRING | không |
| hour_start_utc | TIMESTAMP | không |
| value | DOUBLE | có |
| quality_status | STRING | không |
| missing_reason | STRING | có |
| policy_version | STRING | không |
| lineage_json | STRING | không |

### nessie.aq_gold.fact_aqi_daily

Daily AQI with explicit kind, coverage and eligibility.

- Khóa logic: `series_id, local_date`.
- Partition: `months(local_date)`.
- Location: `s3a://lakehouse/gold/fact_aqi_daily`.
- Grain: One series and Vietnam local day.
- Quan hệ: dim_series.series_id; dim_date.local_date.
- Đầu vào: CAMS model; WAQI native overall; provider eligible slot mean.
- Sử dụng: Daily charts, heatmaps, calendar.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| series_id | STRING | không |
| local_date | DATE | không |
| value | DOUBLE | có |
| value_kind | STRING | không |
| sum_hourly_aqi | DOUBLE | có |
| valid_hours | INT | có |
| expected_hours | INT | có |
| coverage_ratio | DOUBLE | có |
| coverage_kind | STRING | có |
| is_eligible | BOOLEAN | không |
| quality_status | STRING | không |
| missing_reason | STRING | có |
| policy_version | STRING | không |
| lineage_json | STRING | không |

### nessie.aq_gold.fact_aqi_period

Daily sum/count/mean, calendar coverage and extrema.

- Khóa logic: `series_id, period_grain, period_start`.
- Partition: `years(period_start)`.
- Location: `s3a://lakehouse/gold/fact_aqi_period`.
- Grain: One series, monthly/yearly grain and local period start.
- Quan hệ: dim_series.series_id.
- Đầu vào: Eligible daily AQI.
- Sử dụng: Monthly/yearly charts and Expert analysis.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| series_id | STRING | không |
| period_grain | STRING | không |
| period_start | DATE | không |
| period_end | DATE | không |
| sum_daily_aqi | DOUBLE | không |
| valid_days | INT | không |
| expected_days | INT | không |
| coverage_ratio | DOUBLE | không |
| value | DOUBLE | có |
| minimum_daily_aqi | DOUBLE | có |
| maximum_daily_aqi | DOUBLE | có |
| quality_status | STRING | không |
| policy_version | STRING | không |
| lineage_json | STRING | không |

### nessie.aq_gold.stg_metric_period

Internal stage; never a backend fallback.

- Khóa logic: `series_id, metric, granularity, period_start_utc`.
- Partition: `months(period_start_utc)`.
- Location: `s3a://lakehouse/gold/stg_metric_period`.
- Grain: One series, metric, grain and UTC period start.
- Quan hệ: dim_series.series_id.
- Đầu vào: CAMS normalized fields and provider IAQI.
- Sử dụng: Internal dimensional projection only.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| series_id | STRING | không |
| metric | STRING | không |
| granularity | STRING | không |
| period_start_utc | TIMESTAMP | không |
| period_end_utc | TIMESTAMP | không |
| value | DOUBLE | có |
| unit | STRING | không |
| sum_value | DOUBLE | có |
| valid_samples | INT | không |
| expected_samples | INT | không |
| minimum | DOUBLE | có |
| maximum | DOUBLE | có |
| quality_status | STRING | không |
| aggregation_policy | STRING | không |
| lineage_json | STRING | không |

### nessie.aq_gold.publication

Registry publication, gồm pins, inputs, policy và kết quả validation.

- Khóa logic: `publication_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/gold/publication`.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| publication_id | STRING | không |
| parent_id | STRING | có |
| operation | STRING | không |
| snapshots_json | STRING | không |
| inputs_json | STRING | không |
| policies_json | STRING | không |
| validation_json | STRING | không |
| published_at | TIMESTAMP | không |

### nessie.aq_gold.current

Con trỏ channel history tới publication đã kích hoạt.

- Khóa logic: `channel`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/gold/current`.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| channel | STRING | không |
| publication_id | STRING | không |
| snapshots_json | STRING | không |
| published_at | TIMESTAMP | không |

### nessie.aq_gold.dim_source

Provider/model/inventory distinction.

- Khóa logic: `source_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/gold/dim_source`.
- Grain: One source dataset identity.
- Quan hệ: dim_series.source_id; fact_emission.dataset_source_id.
- Đầu vào: Silver series and emission.
- Sử dụng: Source filters and provenance.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| source_id | STRING | không |
| dataset_id | STRING | không |
| source_system | STRING | không |
| dataset_version | STRING | có |
| source_type | STRING | không |
| collection_method | STRING | không |
| temporal_resolution | STRING | không |
| data_origin | STRING | không |

### nessie.aq_gold.dim_location

Geographic identity and independently validated province association.

- Khóa logic: `location_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/gold/dim_location`.
- Grain: One geographic or source-backed immutable request-point identity.
- Quan hệ: dim_series.location_id.
- Đầu vào: Silver location.
- Sử dụng: All dashboards, maps, station/province detail.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| location_id | STRING | không |
| location_type | STRING | không |
| province_id | STRING | có |
| source_location_id | STRING | có |
| latitude | DOUBLE | có |
| longitude | DOUBLE | có |
| display_name | STRING | không |
| geographic_mapping_status | STRING | không |
| spatial_representation | STRING | không |
| valid_from | DATE | có |
| valid_until | DATE | có |
| metadata_json | STRING | không |

### nessie.aq_gold.dim_admin_unit

Versioned province identity.

- Khóa logic: `admin_unit_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/gold/dim_admin_unit`.
- Grain: One province and boundary version.
- Quan hệ: dim_boundary.admin_unit_id.
- Đầu vào: Silver geography.
- Sử dụng: Maps and administrative filters.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| admin_unit_id | STRING | không |
| admin_code | STRING | không |
| admin_name | STRING | không |
| admin_level | STRING | không |
| parent_admin_unit_id | STRING | có |
| boundary_version | STRING | không |
| valid_from | DATE | có |
| valid_until | DATE | có |

### nessie.aq_gold.dim_boundary

Geometry, islands and boundary provenance.

- Khóa logic: `boundary_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/gold/dim_boundary`.
- Grain: One administrative boundary component.
- Quan hệ: dim_admin_unit.admin_unit_id.
- Đầu vào: Silver geography.
- Sử dụng: Maps and geography API.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| boundary_id | STRING | không |
| admin_unit_id | STRING | không |
| geography_id | STRING | không |
| province_id | STRING | không |
| component_id | STRING | không |
| name | STRING | không |
| component_kind | STRING | không |
| boundary_wkb | BINARY | không |
| boundary_sha256 | STRING | không |
| source_file_id | STRING | không |

### nessie.aq_gold.dim_aqi_method

Explicit scientific method identity.

- Khóa logic: `method_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/gold/dim_aqi_method`.
- Grain: One method/origin/applicability identity.
- Quan hệ: dim_series.method_id.
- Đầu vào: Silver series.
- Sử dụng: AQI selection, categories, provenance.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| method_id | STRING | không |
| method_name | STRING | không |
| method_version | STRING | không |
| aqi_origin | STRING | không |
| applicability_profile | STRING | không |
| calculation_policy | STRING | không |

### nessie.aq_gold.dim_series

Compatible analytical lane with active interval.

- Khóa logic: `series_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/gold/dim_series`.
- Grain: One dataset/location/method/applicability identity.
- Quan hệ: dim_source.source_id; dim_location.location_id; dim_aqi_method.method_id.
- Đầu vào: Silver series.
- Sử dụng: Every historical consumer.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| series_id | STRING | không |
| source_id | STRING | không |
| location_id | STRING | không |
| location_grain | STRING | không |
| spatial_representation | STRING | không |
| method_id | STRING | không |
| applicability_profile | STRING | không |
| temporal_support | STRING | không |
| active_from | DATE | có |
| active_until | DATE | có |

### nessie.aq_gold.dim_metric

Prevent index/concentration/unit identity collisions.

- Khóa logic: `metric_id`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/gold/dim_metric`.
- Grain: One metric/unit/verification identity.
- Quan hệ: Measurement/IAQI/emission/regulatory facts.metric_id.
- Đầu vào: Metric stage, native observation and emission.
- Sử dụng: Metric selectors and units.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| metric_id | STRING | không |
| metric_code | STRING | không |
| metric_name | STRING | không |
| metric_category | STRING | không |
| canonical_unit | STRING | có |
| value_kind | STRING | không |
| temporal_aggregation_policy | STRING | không |
| unit_verification_status | STRING | không |

### nessie.aq_gold.dim_date

Leap-year-aware calendar.

- Khóa logic: `local_date`.
- Partition: không phân vùng.
- Location: `s3a://lakehouse/gold/dim_date`.
- Grain: One Vietnam local calendar date.
- Quan hệ: fact_aqi_daily.local_date.
- Đầu vào: Complete calendar years spanning daily AQI.
- Sử dụng: Heatmaps and period selection.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| local_date | DATE | không |
| date_id | INT | không |
| day | INT | không |
| month | INT | không |
| quarter | INT | không |
| year | INT | không |
| days_in_month | INT | không |
| is_leap_year | BOOLEAN | không |

### nessie.aq_gold.fact_emission

Signed reported quantities at one hierarchy level.

- Khóa logic: `record_id`.
- Partition: `years(period_start)`.
- Location: `s3a://lakehouse/gold/fact_emission`.
- Grain: One canonical source inventory record.
- Quan hệ: dim_source.source_id via dataset_source_id; dim_metric.metric_id.
- Đầu vào: Climate TRACE.
- Sử dụng: Admin/Public emissions maps and charts.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| record_id | STRING | không |
| dataset_source_id | STRING | không |
| metric_id | STRING | không |
| dataset_id | STRING | không |
| aggregation_level | STRING | không |
| source_id | STRING | có |
| source_type | STRING | có |
| sector | STRING | có |
| subsector | STRING | có |
| gas | STRING | không |
| period_start | DATE | không |
| period_end | DATE | không |
| period_status | STRING | không |
| quantity | DOUBLE | có |
| unit | STRING | có |
| unit_status | STRING | không |
| latitude | DOUBLE | có |
| longitude | DOUBLE | có |
| source_file_id | STRING | không |
| source_record | STRING | không |
| batch_id | STRING | không |

### nessie.aq_gold.fact_data_quality

Source-specific coverage and eligibility.

- Khóa logic: `series_id, local_date`.
- Partition: `months(local_date)`.
- Location: `s3a://lakehouse/gold/fact_data_quality`.
- Grain: One series and local day.
- Quan hệ: dim_series.series_id.
- Đầu vào: Daily AQI quality state.
- Sử dụng: Quality panels and diagnostics.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| series_id | STRING | không |
| local_date | DATE | không |
| expected_observations | INT | có |
| valid_observations | INT | có |
| coverage_ratio | DOUBLE | có |
| coverage_kind | STRING | không |
| is_eligible | BOOLEAN | không |
| quality_status | STRING | không |
| missing_reason | STRING | có |
| policy_version | STRING | không |

### nessie.aq_gold.fact_regulatory_exceedance

Threshold/window evidence; no fabricated compliance.

- Khóa logic: `series_id, metric_id, local_date, standard_version`.
- Partition: `months(local_date)`.
- Location: `s3a://lakehouse/gold/fact_regulatory_exceedance`.
- Grain: One series, metric, local date and standard.
- Quan hệ: dim_series.series_id; dim_metric.metric_id.
- Đầu vào: Eligible concentration evidence or explicit unavailable state.
- Sử dụng: Admin exceedance evidence.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| series_id | STRING | không |
| metric_id | STRING | không |
| local_date | DATE | không |
| standard_version | STRING | không |
| averaging_window | STRING | không |
| evaluated_concentration | DOUBLE | có |
| threshold | DOUBLE | có |
| exceedance | BOOLEAN | có |
| duration_hours | DOUBLE | có |
| coverage_ratio | DOUBLE | có |
| quality_status | STRING | không |
| missing_reason | STRING | không |
| evaluation_kind | STRING | không |

### nessie.aq_gold.fact_pollutant_measurement

Physical/native values distinct from IAQI.

- Khóa logic: `series_id, metric_id, granularity, period_start_utc`.
- Partition: `months(period_start_utc)`.
- Location: `s3a://lakehouse/gold/fact_pollutant_measurement`.
- Grain: One series, metric identity, grain and period start.
- Quan hệ: dim_series.series_id; dim_metric.metric_id.
- Đầu vào: CAMS concentrations/columns; native provider evidence.
- Sử dụng: Pollutant charts and Expert analysis.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| series_id | STRING | không |
| metric_id | STRING | không |
| metric | STRING | không |
| granularity | STRING | không |
| period_start_utc | TIMESTAMP | không |
| period_end_utc | TIMESTAMP | không |
| value | DOUBLE | có |
| unit | STRING | không |
| sum_value | DOUBLE | có |
| valid_samples | INT | không |
| expected_samples | INT | không |
| minimum | DOUBLE | có |
| maximum | DOUBLE | có |
| quality_status | STRING | không |
| aggregation_policy | STRING | không |
| temporal_support | STRING | không |
| native_value | DOUBLE | có |
| native_unit | STRING | có |
| unit_verification_status | STRING | không |
| lineage_json | STRING | không |

### nessie.aq_gold.fact_environmental_measurement

Verified fields and explicit native uncertainty.

- Khóa logic: `series_id, metric_id, granularity, period_start_utc`.
- Partition: `months(period_start_utc)`.
- Location: `s3a://lakehouse/gold/fact_environmental_measurement`.
- Grain: One series, metric identity, grain and period start.
- Quan hệ: dim_series.series_id; dim_metric.metric_id.
- Đầu vào: CAMS atmosphere/wind; provider native weather.
- Sử dụng: Weather charts and Expert analysis.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| series_id | STRING | không |
| metric_id | STRING | không |
| metric | STRING | không |
| granularity | STRING | không |
| period_start_utc | TIMESTAMP | không |
| period_end_utc | TIMESTAMP | không |
| value | DOUBLE | có |
| unit | STRING | không |
| sum_value | DOUBLE | có |
| valid_samples | INT | không |
| expected_samples | INT | không |
| minimum | DOUBLE | có |
| maximum | DOUBLE | có |
| quality_status | STRING | không |
| aggregation_policy | STRING | không |
| temporal_support | STRING | không |
| native_value | DOUBLE | có |
| native_unit | STRING | có |
| unit_verification_status | STRING | không |
| lineage_json | STRING | không |

### nessie.aq_gold.fact_pollutant_iaqi

Native pollutant IAQI in AQI units.

- Khóa logic: `series_id, metric_id, granularity, period_start_utc`.
- Partition: `months(period_start_utc)`.
- Location: `s3a://lakehouse/gold/fact_pollutant_iaqi`.
- Grain: One series, metric identity, grain and period start.
- Quan hệ: dim_series.series_id; dim_metric.metric_id.
- Đầu vào: WAQI and Ninjas components.
- Sử dụng: Provider pollutant history and station detail.

| Cột | Kiểu Spark / Iceberg | Cho phép NULL |
| --- | --- | --- |
| series_id | STRING | không |
| metric_id | STRING | không |
| metric | STRING | không |
| granularity | STRING | không |
| period_start_utc | TIMESTAMP | không |
| period_end_utc | TIMESTAMP | không |
| value | DOUBLE | có |
| unit | STRING | không |
| sum_value | DOUBLE | có |
| valid_samples | INT | không |
| expected_samples | INT | không |
| minimum | DOUBLE | có |
| maximum | DOUBLE | có |
| quality_status | STRING | không |
| aggregation_policy | STRING | không |
| temporal_support | STRING | không |
| native_value | DOUBLE | có |
| native_unit | STRING | có |
| unit_verification_status | STRING | không |
| lineage_json | STRING | không |

