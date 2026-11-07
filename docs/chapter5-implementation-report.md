# Tài liệu tổng hợp triển khai phục vụ Chương 5

## 1. Thông tin phiên bản repository

- Đề tài: Data Lakehouse hỗ trợ phân tích chất lượng không khí tại Việt Nam. Nhánh `backup_supabase`, commit `ce6ccc7e8827359d680597efe91b0493383f8e26`, commit lúc 2026-11-03 09:15:33 +0700. Phân tích trạng thái working tree ngày 03/11/2026; có hai tài liệu chưa được Git theo dõi trước khi lập báo cáo: `docs/bao-cao-kien-truc-dashboard-api.md`, `docs/dashboard-gold-sequence.mmd`. Commit không đảm bảo bao gồm mọi nội dung local chưa theo dõi.
- Quy ước: **Mã** = có định nghĩa/cài đặt; **bằng chứng lịch sử** = kết quả được lưu trong repo và có phạm vi/thời điểm riêng; **chưa xác minh** = không có đủ bằng chứng hiện tại. DDL không chứng minh bảng đang tồn tại hay có dữ liệu; lịch DAG không chứng minh DAG đã bật hoặc chạy thành công. Không đọc giá trị bí mật để đưa vào báo cáo. Không chạy pipeline hoặc thay đổi dữ liệu để lập tài liệu này.

## 2. Tổng quan triển khai và kiến trúc thực tế

`README.md`, `docker-compose.yml`, `docs/README.md` mô tả kiến trúc. Cloud cung cấp Supabase PostgreSQL/Storage và các collector bên ngoài phạm vi mã; local nhận dữ liệu qua staging hoặc Landing, xử lý Spark, lưu MinIO/Iceberg với catalog Nessie, truy vấn Trino, phục vụ FastAPI và React. Airflow điều phối; PostgreSQL local là metadata Airflow. Backend và frontend chạy riêng, không phải service trong Compose.

```text
Nguồn file → data/landing → Bronze raw + manifest → Silver Iceberg ┐
Supabase DB + Storage → rclone staging → Bronze → Silver Iceberg ──┤
                     Airflow → Spark                                ↓
                         MinIO ← Iceberg/Nessie ← Gold facts/marts → Trino → FastAPI → React
```

| Thư mục | Vai trò và căn cứ |
|---|---|
| `airflow/dags`, `airflow/tests` | Ba DAG, cấu hình, kiểm thử điều phối. |
| `spark/jobs/{bronze,silver,gold}`, `spark/config` | Job xử lý, helper, kiểm thử và cấu hình Spark. |
| `lakehouse/{silver,gold}` | DDL, contract, schema và runbook; Bronze là raw object. |
| `docker`, `docker-compose.yml`, `scripts` | Image, cấu hình Trino, khởi tạo và công cụ vận hành/kiểm tra. |
| `backend/app`, `backend/tests` | FastAPI, repository, ETL Parquet và kiểm thử. |
| `frontend/src`, `frontend/tests`, `frontend/public` | React dashboard, dữ liệu địa lý tĩnh, kiểm thử. |
| `docs`, `reports` | Tài liệu và hồ sơ nghiệm thu; một số artifact tạm đã dọn. |
| `data/landing`, `data/supabase-sync` | Input/staging local; dữ liệu nguồn không nhất thiết có trong clone. |

### Công nghệ và phiên bản được khai báo

| Công nghệ | Phiên bản/cấu hình | Căn cứ |
|---|---|---|
| Spark / Scala / Java | 3.5.4 / 2.12 / Temurin 11.0.31 | `docker/spark/Dockerfile` |
| Iceberg / Nessie / Trino | 1.7.1 / 0.104.5 / 476 | `docker-compose.yml`, `docker/spark/Dockerfile` |
| Airflow / Python image | 2.10.5 / 3.12 | `docker/airflow/Dockerfile` |
| PostgreSQL | 16.6-alpine | `docker-compose.yml` |
| MinIO / client | `latest` / `latest-dev`, không pin phiên bản cố định | `docker-compose.yml` |
| ecCodes / ecbuild / Hadoop AWS | 2.42.0 / 3.8.5 / 3.3.4 | `docker/spark/Dockerfile` |
| rclone | 1.75.2 | `docker-compose.yml` |
| React / TypeScript / Vite / Leaflet | ^19.2.8 / ~6.0.2 / ^8.3.0 / ^1.9.4; khoảng phiên bản, không phải chứng nhận phiên bản runtime | `frontend/package.json` |
| FastAPI, Pydantic, Uvicorn, PyArrow | Không pin trong requirements | `backend/requirements.txt` |
| Supabase | Dịch vụ cloud, phiên bản không xác minh | `docs/supabase/README.md` |

## 3. Thu thập và đồng bộ dữ liệu

### Nguồn và phương thức

| Nguồn | Đầu vào, thu thập và tần suất có thể xác minh | Kiểm tra/xử lý, căn cứ |
|---|---|---|
| WAQI historical | CSV ngày tại `data/landing/waqi/historical`; cách tải và lịch cập nhật không có bằng chứng trong repo. | Bronze giữ file; Silver chuẩn hóa station/variable và chỉ số provider, không coi IAQI là nồng độ. `spark/jobs/silver/waqi_bronze_to_silver.py` |
| WAQI live | Payload JSON từ Supabase Storage, theo giờ thu thập; cách gọi API và cron cloud không có mã. | Chọn run hợp lệ, xác minh manifest/hash; giữ actual observation time và AQI provider. `spark/jobs/bronze/supabase_to_bronze.py`, `spark/jobs/silver/supabase_bronze_to_silver.py` |
| API Ninjas | JSON cloud theo giờ; địa điểm thành phố làm proxy tỉnh; lịch collector thực tế chưa xác minh. | Thời điểm observation thực không biết để NULL; snapshot dựa trên giờ UTC của collection, chọn collection mới nhất khi trùng khóa; conflict cùng timestamp gây lỗi. `spark/jobs/silver/supabase_bronze_to_silver.py`, `lakehouse/silver/README.md` |
| CAMS EAC4 | GRIB tại `CAMS/EAC4`, dữ liệu analysis tức thời, bộ hourly 20 biến; cách tải và lịch cập nhật không xác minh. Có contract riêng cho dữ liệu 3 giờ. | Kiểm tra metadata, grid/time và 20 biến; dùng ecCodes; chuẩn hóa đơn vị. `spark/jobs/silver/cams_bronze_to_silver.py`, `cams_physics.py` |
| Climate TRACE | CSV `climate_trace/climate_trace_vietnam`, kỳ tháng/năm; không có lịch tải xác minh. | Chuẩn hóa phân cấp sector, loại trùng chính xác, conflict khóa gây lỗi; đơn vị khối lượng không xác minh từ CSV, không tự gán tấn. `spark/jobs/silver/climate_trace_bronze_to_silver.py` |
| Địa giới/hành chính | Hai bộ `reference/vietnam_administrative_divisions` (JSON/CSV/metadata) và `reference/vietnamese-provinces-database` (JSON/GeoJSON/metadata); lịch cập nhật không xác minh. | Chuẩn hóa mã dạng chuỗi, mapping, geometry và lineage; 34 tỉnh/thành và hai thành phần quần đảo. `spark/jobs/silver/admin_bronze_to_silver.py` |
| ERA5 | Được nhắc trong inventory, thiếu đầu vào tại thời điểm nghiệm thu; không khẳng định pipeline đã nạp. | `reports/medallion_migration/VALIDATION.md` |

Danh sách file đã đăng ký và dạng đầu vào: `docs/lakehouse/landing-to-bronze.md`. Landing là thư mục file host, mount read-only vào Spark; không đồng nhất với Supabase Storage. Việc file xuất hiện ở Landing không chứng minh lịch tự tải.

### Supabase: những gì có và không có trong repository

| Thành phần | Thông tin xác minh | Căn cứ |
|---|---|---|
| Edge Functions | Không tìm thấy source cloud, tên hay chức năng từng function; **chưa xác minh**. | `docs/supabase/README.md` nói rõ source collector không nằm trong repo. |
| Cron Jobs cloud | Không có định nghĩa hoặc lịch có thể xác minh; **chưa xác minh**. Lịch Airflow local không phải cron cloud. | `docs/supabase/README.md`, `airflow/dags/supabase_daily_to_gold.py` |
| PostgreSQL | Local đọc `public.collection_runs` chứa run ID, source, scheduled hour UTC, attempt, status, số expected/success/failed, đường dẫn và SHA-256 manifest. Không đủ căn cứ liệt kê bảng cloud lưu latest khác. | `spark/jobs/bronze/supabase_to_bronze.py` |
| Storage | Bucket mặc định `raw-api`: `<source>/<YYYY>/<MM>/<DD>/<HH>/<run_id>/manifest.json` và `<target>.raw.json`, source `waqi` hoặc `api_ninjas`, giờ UTC. | `docs/supabase/README.md` |
| Cloud → local | Audit run `succeeded`/`partial`, rclone 24 prefix UTC tương ứng một ngày Việt Nam vào `data/supabase-sync/<source>/<batch_id>/`; Spark đối chiếu manifest và hash, ghi Bronze. REST fallback có trong code khi không dùng staging. | `airflow/dags/supabase_daily_to_gold.py`, `spark/jobs/bronze/rclone_supabase_day.sh`, `supabase_to_bronze.py` |
| Thiếu/lỗi/lặp | Audit mặc định cho phép thiếu tối đa 23/24 giờ mỗi source, configurable; missing không sinh record. Rclone và task có retry; batch identity ổn định khi retry cùng DagRun; manifest/hash sai hoặc input conflict gây lỗi. | `airflow/dags/lakehouse_config.py`, `lakehouse_airflow.py`, `docs/supabase/README.md` |

Không tìm thấy đường truy cập trực tiếp Supabase trong các router dashboard: luồng được chứng minh là Supabase → pipeline → Gold → Trino → API; không khẳng định dashboard đọc latest trực tiếp từ Supabase.

## 4. Triển khai nền tảng Data Lakehouse

### Docker Compose

| Service | Vai trò |
|---|---|
| `postgres` | PostgreSQL metadata Airflow, volume `postgres-data`, healthcheck. |
| `airflow-init` | Migration, tạo admin và pool `bronze_sync` 2 slot, `iceberg_writer` 1 slot; one-shot. |
| `airflow-webserver`, `airflow-scheduler` | Airflow LocalExecutor; DAG mới mặc định paused, timezone Việt Nam. |
| `docker-proxy` | Proxy Docker API cho DockerOperator; trên network riêng nội bộ, có quyền POST nên vẫn là giao diện đặc quyền. |
| `minio`, `minio-init` | Object storage và one-shot tạo bucket `lakehouse`, các prefix `bronze`, `silver`, `gold`. |
| `nessie` | Catalog versioned, ref `main`, RocksDB trong volume `nessie-data`. |
| `spark-master`, `spark-worker` | Cluster Spark; worker cấu hình 2 cores/2 GiB, code và input mount read-only. |
| `trino` | SQL engine, Iceberg connector. |

Căn cứ: `docker-compose.yml`, `scripts/init-minio.sh`. `lakehouse-net` là bridge chung, `docker-api-net` internal riêng; named volumes lưu PostgreSQL, MinIO, Nessie; các named bind volume đưa jobs/config/DDL và Landing/staging vào task container. `depends_on`/healthcheck kiểm soát thứ tự khởi động, không chứng minh dịch vụ hiện khỏe. Image Spark tùy chỉnh bổ sung ecCodes, thư viện Python, Iceberg runtime/AWS, Hadoop S3A; image Airflow thêm requirements; Docker proxy có Dockerfile riêng.

Spark catalog `nessie` dùng Nessie API v2, ref `main`, warehouse `s3a://lakehouse/`, Iceberg S3FileIO và endpoint MinIO; Trino catalog `iceberg` dùng Nessie API/ref tương ứng và native S3 đến cùng bucket. Vì vậy Spark ghi `nessie.silver`/`nessie.gold`, Trino đọc `iceberg.silver`/`iceberg.gold`. Bronze dùng raw object và sidecar chứ không phải bảng Iceberg. Nessie lưu metadata catalog, còn file bảng lưu trong MinIO; Iceberg không phải service. Căn cứ: `spark/config/spark-defaults.conf`, `docker/trino/etc/catalog/iceberg.properties`. Các biến xác thực chỉ tham chiếu qua môi trường, không ghi giá trị ở đây.

## 5. Pipeline Bronze – Silver – Gold

### Bronze

`spark/jobs/bronze/landing_to_bronze.py` copy nguyên bytes, giữ cây thư mục, tính SHA-256, kích thước và source path. Batch ví dụ `bronze/cams/eac4/ingestion_date=<UTC-date>/batch_id=<id>/` có `files/`, `_file_metadata/` Parquet và `_ingestion_manifest/` JSON, `_SUCCESS`. Chỉ batch có marker hoàn tất được Silver đọc. Retry cùng batch kiểm tra object đã có và tiếp tục thiếu; thay đổi bytes trong cùng batch gây lỗi. `supabase_to_bronze.py` chọn attempt hợp lệ, đối chiếu manifest/hash và đưa raw JSON từ staging hoặc REST fallback vào Bronze. Chi tiết: `docs/lakehouse/landing-to-bronze.md`, `docs/supabase/README.md`.

### Silver

DDL `lakehouse/silver/silver.sql`; xử lý chung `spark/jobs/silver/common.py`. Dataset ID dựa trên nguồn/tên/version, logical run dựa dataset + Bronze batch + pipeline version; physical attempt riêng. Batch/version thành công được skip, bản ghi trùng chính xác được đếm, conflict khóa làm lỗi. `ingestion_run` và `data_quality_issue` lưu trạng thái/QC; batch thất bại có thể để lại chunk nên Gold chỉ lấy run thành công. Missing giữ NULL và lý do; không biến giá trị 0 hợp lệ thành thiếu.

CAMS kiểm tra grid, thời gian, 20 biến, analysis step zero; lưu cube và nguồn. PM kg/m³ → µg/m³ nhân 10⁹; khí kg/kg → µg/m³ dùng mật độ khí tại model level 60 và nhân 10⁹; cột kg/m² → mg/m²; K → °C, Pa → hPa. Mật độ tính từ hybrid coefficients, áp suất bề mặt, nhiệt độ và độ ẩm model đồng bộ, không dùng áp suất mực biển thay thế. Không resample dữ liệu 3 giờ thành hourly mean trong Silver (`cams_physics.py`, `docs/lakehouse/SILVER.md`).

WAQI lịch sử giữ chỉ số ngày/provider; WAQI live giữ thời gian đo thực và chỉ số provider. API Ninjas là city proxy, collection clock không phải thời gian đo; trùng khóa chọn collection mới nhất, hòa timestamp mà khác giá trị thì fail. Climate TRACE giữ grain nguồn/kỳ/sector, unit chưa biết để unknown. Địa lý ghi mapping và geometry, giữ mã có số 0 đầu (`spark/jobs/silver/*_bronze_to_silver.py`, `lakehouse/silver/README.md`).

Nội suy: luồng ETL Parquet riêng `backend/app/etl/eac4.py` chỉ ghi metadata linear cho `t2m`, `d2m`, `sp`, `mslp`, `u10`, `v10` và PCHIP cho các metric còn lại khi `temporal_origin=interpolated`; chưa tìm thấy phép nội suy tương ứng trong mã ETL này, do đó không khẳng định thuật toán đã chạy hay Spark Silver thực hiện nội suy đó. Gold v2 dùng trung bình khoảng theo hình thang trong tính AQI mô hình, khác với việc tạo quan trắc độc lập. Tổng hợp không gian dùng diện tích giao grid–địa giới và coverage, không gọi là nội suy trạm (`spark/jobs/gold/spatial.py`, `docs/lakehouse/GOLD.md`).

### Gold và publication

Gold đọc Silver thành công, pin snapshot đầu vào, tạo fact/dimension/mart, kiểm tra rồi publish release/timeline. Grain concentration cơ bản là series × giờ UTC × metric; dữ liệu CAMS vùng là trung bình theo diện tích giao, không phải phép đo trạm. Tổng hợp ngày/tháng dùng mẫu có sẵn, tháng tính theo sum/count, không lấy trung bình AQI tháng. 34 tỉnh/thành, gắn Hoàng Sa/Trường Sa vào tỉnh tương ứng. `spark/jobs/gold/run.py`, `spatial.py`, `marts.py`, `publication.py`, `timeline.py`, `docs/lakehouse/GOLD.md`.

Có ba semantics: VN_AQI tham chiếu cần monitoring hourly mean đủ điều kiện; CAMS instantaneous không tự đủ điều kiện nên NULL/reason; AQI mô hình `cams-model-aqi-trapezoidal-v2` là ước tính riêng cho PM2.5, PM10, CO, NO₂, SO₂, O₃; provider AQI là chỉ số nguồn riêng. Model dùng halo 11 giờ và endpoint cuối, NowCast 12 slot, không publish ngoài scope. Phát thải và WAQI native giữ channel riêng. Correction/withdrawal/timeline và rollback pin snapshots; projection ngày tăng tốc đọc lịch sử. Writer phải tuần tự, pool local không phải distributed lock. Xem `spark/jobs/gold/{model_aqi,aqi/engine,publication,historical_projection}.py`, `lakehouse/gold/RUNBOOK.md`.

### Danh sách bảng được định nghĩa

Các tên sau là định nghĩa trong mã, **không phải khẳng định hiện đang có bảng hoặc số liệu**. Bronze không có bảng Iceberg. DDL Silver: `lakehouse/silver/silver.sql`; Gold: `lakehouse/gold/gold.sql`; `serve_air_quality_daily` được tạo trong `spark/jobs/gold/historical_projection.py`.

| Tầng/nhóm | Bảng |
|---|---|
| Silver metadata/QC | `dataset`, `ingestion_run`, `data_quality_issue`, `variable` |
| Silver địa lý | `admin_unit`, `admin_unit_source`, `admin_boundary` |
| Silver CAMS | `cams_grid`, `cams_grid_point`, `cams_cube_source`, `cams_cube`, `cams_cube_standard_source`, `cams_cube_standard` |
| Silver WAQI | `waqi_station`, `waqi_station_source`, `waqi_station_variable`, `waqi_daily_observation`, `waqi_hourly_observation`, `waqi_hourly_measurement` |
| Silver Climate TRACE | `emission_aggregate`, `emission_source`, `emission_source_observation` |
| Silver API Ninjas | `province_air_quality_location`, `province_air_quality_hourly_observation`, `province_air_quality_hourly_measurement` |
| Gold dimensions/bridge | `dim_admin_unit`, `dim_geo_component`, `dim_location`, `dim_air_quality_series`, `dim_metric`, `bridge_source_variable_metric`, `dim_date`, `dim_hour`, `dim_aqi_method`, `ref_aqi_breakpoint`, `bridge_cams_region_weight` |
| Gold facts/marts | `fact_air_quality_hourly`, `fact_aqi_pollutant_hourly`, `fact_aqi_hourly`, `fact_aqi_pollutant_daily`, `fact_aqi_daily`, `mart_air_quality_hourly`, `mart_air_quality_daily`, `mart_air_quality_monthly`, `mart_source_quality_daily`, `fact_measurement_provenance`, `fact_environmental_hourly`, `mart_environmental_daily`, `mart_environmental_monthly`, `fact_air_quality_hourly_estimated`, `fact_model_aqi_hourly`, `fact_model_aqi_daily` |
| Gold native | `fact_waqi_station_daily_native`, `fact_emission_aggregate_native`, `fact_emission_source_native`, `mart_emission_country_period_native` |
| Gold điều khiển/serving | `gold_release`, `gold_current_release`, `gold_timeline`, `gold_timeline_current`, `gold_serving_manifest`, `serve_air_quality_daily` |

### Spark jobs và pipeline

| Pipeline/job | Input → thao tác → output | Kích hoạt / mã |
|---|---|---|
| Landing Bronze | Năm dataset file → inventory/hash, copy raw, manifest → prefix Bronze | Manual/DAG; `spark/jobs/bronze/landing_to_bronze.py` |
| Supabase Bronze | `collection_runs` + raw JSON → audit/hash/copy → Bronze | Daily DAG/manual; `spark/jobs/bronze/supabase_to_bronze.py` |
| CAMS Silver | Bronze GRIB → QC grid/time, chuyển đổi vật lý → CAMS cube/metadata | Landing DAG/manual; `spark/jobs/silver/cams_bronze_to_silver.py` |
| WAQI Silver | Bronze CSV → chuẩn station/variable/ngày → WAQI daily | Landing DAG/manual; `spark/jobs/silver/waqi_bronze_to_silver.py` |
| Admin Silver | Hai nguồn địa giới → mapping/geometry → admin tables | Landing DAG/manual; `spark/jobs/silver/admin_bronze_to_silver.py` |
| Climate TRACE Silver | CSV → normalize hierarchy/dedupe → emission tables | Landing DAG/manual; `spark/jobs/silver/climate_trace_bronze_to_silver.py` |
| Supabase Silver | WAQI/API Ninjas JSON → snapshot, observation/measurement, QC → provider Silver | Daily DAG/manual; `spark/jobs/silver/supabase_bronze_to_silver.py` |
| CAMS Gold | Silver thành công → spatial aggregation, AQI model, marts, validate/publish → facts/marts/release | Hai DAG/manual; `spark/jobs/gold/run.py`, `adapters.py`, `model_aqi.py` |
| Native/provider Gold | WAQI/Climate TRACE hoặc live Silver → giữ grain/provider semantics → native/provider facts và publication | Landing/daily DAG; `spark/jobs/gold/native_sources.py`, `supabase_live.py`, `run.py` |
| Gold vận hành | Input snapshot/release → kiểm tra, projection, timeline, retention report, reset có chủ đích | Manual/DAG; `check_cams_inputs.py`, `historical_projection.py`, `manage_timeline.py`, `reset_cams.py`, `retention.py` |

### Airflow DAG

| DAG | Lịch và phạm vi | Task/phụ thuộc, retry | Mã |
|---|---|---|---|
| `landing_batch_to_gold` | Manual; năm dataset Landing. Cấu hình rỗng mặc định publish Gold, CAMS từ 2003-01-01 đến 2026-01-02 exclusive, chunk 14 ngày; Silver vẫn đọc toàn input. | validate → check → năm nhánh Bronze → Silver → join → tùy chọn native Gold → CAMS chunks. | `airflow/dags/landing_batch_to_gold.py` |
| `silver_cams_to_gold` | Manual; CAMS Silver sẵn có → Gold; mặc định `reset_cams=true`, chunk 14 ngày. Reset có thể xóa CAMS hiện hành của toàn namespace kể cả khi chỉ chọn một phần ngày. | services → validate → preflight → reset/keep → mapped builds → refresh serving. | `airflow/dags/silver_cams_to_gold.py` |
| `supabase_daily_to_gold` | `30 0 * * *` giờ Việt Nam, ngày trước đó, `catchup=True`, tối đa một active run; DAG mới paused. | window → services → S3 config → audit → rclone hai nhánh → Bronze → Silver → WAQI Gold → Ninjas Gold. Ninjas Silver chờ cả WAQI Silver và Ninjas Bronze. | `airflow/dags/supabase_daily_to_gold.py` |

Default DAG retries 0; task cụ thể override: check services 2 lần/2 phút, audit Supabase 6 lần/15 phút, rclone 2 lần/5 phút; Spark helper mặc định 1 lần/10 phút trừ override. Xem `airflow/dags/lakehouse_airflow.py`. Logs Airflow mount `airflow/logs`; `FILE_PROGRESS` ghi tiến độ file. Một lần trigger mới có batch khác, retry cùng run giữ identity. Lịch là cấu hình, không chứng minh vận hành tự động.

## 6. Backend và API

`backend/app/main.py` tạo FastAPI, GZip và xử lý `DataSourceUnavailable` bằng 503; `api/router.py` gom router dưới `/api`. `schemas` định nghĩa response/validation; `services` xử lý truy vấn thời gian, analytics, projection; `repositories/gold` truy vấn Trino và snapshot/timeline; `repositories/parquet` và `app/etl` là đường xử lý khác còn trong mã. Factory hiện chỉ chấp nhận `DASHBOARD_DATA_SOURCE=gold`; không suy từ sự tồn tại của repository Parquet rằng nó được chọn trong runtime mặc định (`backend/app/repositories/factory.py`). Trino URI, schema, channel cấu hình qua môi trường, mặc định Gold. Không có kết nối Supabase trực tiếp được xác minh trong API.

Dashboard truy vấn theo giờ/ngày/tháng; `start`/`end`, nguồn và các semantic selector được kiểm tra, ngày không hợp lệ trả 422. Gold history resolve timeline/snapshot, cursor/limit cho pagination; endpoint riêng cho AQI model và lịch tỉnh. `admin_code` và pollutant có ở Gold endpoints, không nên khẳng định mọi endpoint đều lọc theo station. Cache analytics trong process tối đa 32 mục và kiểm tra generation trước khi dùng; frontend cũng có cache yêu cầu (`backend/app/services/dashboard.py`, `frontend/src/features/dashboard/api/dashboardTransport.ts`). Không thấy authentication/authorization User/Admin trong router/main; đường dẫn admin là phân loại giao diện, không chứng minh phân quyền. Validation Pydantic/FastAPI và kiểm tra khoảng, pattern/limit có trong route.

### Bảng endpoint

Tất cả method GET, prefix `/api`. Nguồn Gold thông qua Trino trừ health; chế độ dashboard hiện được factory cho phép là Gold. Căn cứ `backend/app/api/routes/{health,dashboard,gold,emissions}.py` và `backend/app/repositories/gold/`.

| Path | Chức năng / nguồn |
|---|---|
| `/health` | Trạng thái process đơn giản; không xác nhận Trino/dữ liệu. |
| `/dashboard`, `/admin/dashboard` | Projection dashboard User/Admin; Gold Trino; lọc resolution, thời gian và semantic selector. |
| `/dashboard/analytics` | Thống kê theo tỉnh, metric và thời gian; Gold. |
| `/gold/air-quality` | Chuỗi nồng độ theo resolution, khoảng, pollutant, admin, release, limit. |
| `/gold/map` | Snapshot bản đồ theo pollutant, thời điểm, release và semantic selector. |
| `/gold/source-quality`, `/gold/admin/summary` | Chất lượng nguồn và tổng quan admin của release. |
| `/gold/native/emissions` | Phát thải native theo pollutant/kỳ/năm/cấp tổng hợp/loại nguồn. |
| `/gold/history`, `/gold/history/catalog` | Lịch sử timeline có cursor và danh mục timeline/segments. |
| `/gold/history/aqi-distribution`, `/gold/history/quality` | Phân bố AQI và chất lượng lịch sử theo scope. |
| `/gold/provinces/{admin_code}/aqi-calendar` | Lịch AQI tỉnh theo số tháng và selector. |
| `/gold/environmental` | Chỉ số môi trường tại tỉnh, release và thời điểm bắt buộc. |
| `/gold/model-aqi` | AQI model theo giờ/ngày, thời gian/tỉnh/timeline/method. |
| `/admin/emissions/catalog`, `/admin/emissions/overview`, `/admin/emissions/sources` | Danh mục, tổng quan và danh sách phân trang Climate TRACE native; các filter pollutant, kỳ, năm, sector, source type, tìm kiếm tùy endpoint. |

`backend/tests/` có các test về analytics, lịch sử Gold, model AQI, calendar, emissions, ETL, geography và hiệu năng; sự tồn tại test không chứng minh test vừa chạy hoặc pass. `backend/README.md`, `docs/dashboard/run-dashboard.md` hướng dẫn cài/chạy. Không khẳng định các tham số có mặt ở mọi route hoặc có lọc trạm thực nếu code route không cung cấp.

## 7. Frontend và dashboard

React/TypeScript/Vite; `frontend/src/App.tsx` tự ánh xạ pathname, lazy-load: `/` và `/admin` là admin, `/user` là user, `/admin/emissions` là phát thải, `/{user|admin}/province/{code}` là chi tiết tỉnh, đường khác hiện 404. Không thấy cơ chế đăng nhập hay chặn truy cập route admin ở `App.tsx`. `vite.config.ts` proxy `/api` tới backend trong dev/preview; production hosting chưa xác minh.

| Chức năng | Nguồn/API và căn cứ |
|---|---|
| Dashboard người dùng: bản đồ tỉnh, KPI, chất ô nhiễm, lựa chọn kỳ/thời gian, so sánh, tình trạng dữ liệu | `/api/dashboard` qua `features/dashboard/api/dashboardApi.ts`; `pages/user/UserDashboard.tsx`, `DashboardFilters.tsx`, `DashboardComparison.tsx`. |
| Dashboard quản lý: tổng quan, khu vực ưu tiên, thống kê và biểu đồ | `/api/admin/dashboard`, `/api/dashboard/analytics`; `pages/admin/AdminDashboard.tsx`, `AdminAnalytics.tsx`, `useDashboardAnalytics.ts`. |
| Bản đồ, ranh giới và lớp nền | Leaflet/React Leaflet, GeoJSON local trong `frontend/public/data`; số liệu API dashboard/Gold; `features/geography/VietnamProvinceMap.tsx`, `ProvinceBoundaryLayer.tsx`, `WorldBasemap.tsx`. |
| Chuỗi thời gian, biểu đồ so sánh/phân bố | Dashboard/analytics và Gold history; `features/analytics/TrendChart.tsx`, `PollutionAnalytics.tsx`, `GoldAnalyticsPanel.tsx`. |
| Chi tiết tỉnh, lịch AQI, các biến môi trường | `/api/gold/provinces/{code}/aqi-calendar`, `/api/gold/environmental` và Gold client; `pages/ProvinceDetail.tsx`, `AQICalendarHeatmap.tsx`, `goldApi.ts`. |
| Phát thải quản lý | `/api/admin/emissions/{catalog,overview,sources}`, dữ liệu native Climate TRACE; `pages/admin/AdminEmissions.tsx`, `features/emissions/api.ts`. |
| Chất lượng/provenance | Metadata dashboard và `/api/gold/history/quality`; `DataQualityPanel.tsx`, `SourceDetails.tsx`, `GoldAnalyticsPanel.tsx`. |

Không tìm thấy một nguồn mock production rõ ràng trong `frontend/src`; fixture/mock có trong `frontend/tests`, backend tests và dữ liệu Parquet mẫu `backend/data/samples`. Các giá trị tĩnh như GeoJSON/nhãn là tài nguyên tham chiếu, không phải bằng chứng dữ liệu quan trắc live. Khi thiếu publication backend trả 503; không suy diễn có dữ liệu thay thế. `reports/dashboard/gold-only/REPORT.md` ghi nhận một số mảng tương thích admin rỗng khi không có ước lượng, chưa hoàn thiện lưu toàn bộ filter vào URL/back-forward, selector lịch AQI provider và kiểm tra accessibility đầy đủ. Đó là báo cáo tại thời điểm của nó, cần đối chiếu giao diện hiện chạy trước khi kết luận hiện trạng.

## 8. Kiểm thử và kết quả vận hành

Các số dưới đây là **báo cáo lịch sử có phạm vi**, không phải phép đo mới của lần phân tích này. Nhiều log thô tạm được tài liệu cho biết đã dọn; không thể kiểm tra lại toàn bộ bằng chứng gốc. Không suy ra trạng thái database hiện tại.

| Bằng chứng được lưu | Kết quả và giới hạn |
|---|---|
| `reports/medallion_migration/VALIDATION.md` ngày 31/10/2026 | Nghiệm thu bounded 5 dataset, CAMS pilot 3 giờ, không chứng nhận full archive lúc đó. Báo cáo 34.500 giá trị Silver, 612 nồng độ và 1.428 giá trị môi trường Gold; WAQI live/API Ninjas khi đó thiếu input thực, chỉ fixture/regression. Các log gốc được nêu là đã dọn. |
| Cùng báo cáo | Framework 7, Silver 34, Gold 32, Airflow config 11 test pass; log tạm đã dọn. Pilot Gold 36,28 giây với `local[1]`, driver 2 GiB; không ngoại suy thành throughput toàn kho. |
| `reports/gold/airflow_readiness/VALIDATION.md` ngày 31/10 | Ba DAG import; thực chạy `silver_cams_to_gold` cho một ngày trong schema test, không chạy Landing/Supabase DAG, không chạy reset 601 chunk production trong lần nghiệm thu này. Trino báo 4.896 nồng độ, 11.424 giá trị môi trường, 816 AQI model giờ, 34 AQI model ngày. Hồ sơ ghi 25 test cấu hình Airflow và 63 Gold test + 58 subtest pass. |
| `reports/gold/quality_20261101/summary.md` ngày 01/11 | Báo cáo audit Trino sau CAMS DAG: 201.622 timestamp, 34 series, 41.130.888 nồng độ và 95.972.072 giá trị môi trường; timeline 601 segment, không gián đoạn/withdrawn theo báo cáo. Kiểm tra distinct-key toàn bộ vượt bộ nhớ Trino nên uniqueness chưa chứng nhận. Đây là kết quả sau thời điểm báo cáo 31/10; không mâu thuẫn với việc full reset chưa chạy trong lần nghiệm thu trước. Cần đối chiếu file chi tiết mà summary dẫn trước khi trích dẫn chính thức. |
| `reports/dashboard/gold-only/REPORT.md` | Ghi nhận kiểm thử backend/browser và giới hạn AQI đủ điều kiện, một số test skipped; không coi là chứng nhận production. Artifact screenshot/log được nói đến có thể đã dọn. |
| `backend/tests`, `frontend/tests`, `airflow/tests`, `spark/jobs/*/tests`, `scripts/tests` | Có mã unit/integration/probe; không chạy lại trong lần phân tích tài liệu này. |

Thời gian phản hồi API, dung lượng hiện tại, số lượng bản ghi hiện tại, kết quả test hiện tại, ảnh giao diện hiện tại: **chưa xác minh**. `airflow/logs` có log scheduler local nhưng log parse/scheduler riêng không đủ để khẳng định mọi DagRun và task thành công. Không lấy healthcheck hay test fixture làm bằng chứng dữ liệu production.

## 9. Bảng tổng hợp trạng thái triển khai

| Thành phần | Trạng thái theo mã và bằng chứng | Giới hạn |
|---|---|---|
| Hạ tầng Compose | Có cấu hình và báo cáo chạy trong phạm vi kiểm thử | Trạng thái service hiện tại chưa xác minh; image MinIO không pin. |
| Landing/Bronze/Silver năm dataset | Có mã/DDL, nghiệm thu real bounded theo báo cáo 31/10 | Không suy ra đầy đủ dữ liệu hiện hành. |
| Supabase WAQI/API Ninjas | Adapter, audit, rclone và DAG có mã | Collector/cron cloud vắng mặt; báo cáo 31/10 chưa nghiệm thu live production. |
| CAMS Gold | Có fact/mart, AQI model, publication và báo cáo audit 01/11 | Audit không chứng nhận uniqueness toàn bộ; không xác minh trạng thái hiện tại. |
| Climate TRACE/WAQI native | Có xử lý và bằng chứng bounded | Đơn vị khối lượng Climate TRACE chưa xác minh; WAQI IAQI không phải nồng độ. |
| Backend/Frontend | Route, giao diện, kiểm thử và báo cáo browser có trong repo | Chưa xác minh môi trường hiện tại, phân quyền admin, hosting production. |
| ERA5 | Có tham chiếu inventory | Thiếu input trong báo cáo; không xác nhận nạp. |
| Multi-host writer | Pool/lock local | Không có bảo đảm khóa phân tán giữa các host theo runbook. |

## 10. THÔNG TIN CẦN BỔ SUNG THỦ CÔNG

| Thông tin chưa xác minh | Vì sao cần / cách thu thập |
|---|---|
| Phần cứng, OS, phiên bản Docker thực tế | Đặt kết quả hiệu năng trong ngữ cảnh; ghi CPU, RAM, ổ đĩa và phiên bản từ máy vận hành. |
| Định nghĩa collector, Edge Functions, cron và bảng latest Supabase | Xác minh tần suất, logic thu thập và khả năng phục hồi; xuất metadata/mã cloud đã loại bí mật từ dashboard hoặc người quản trị. |
| Trạng thái hiện hành của DAG, thành công/thất bại, giờ chạy và batch | Phân biệt lịch khai báo với vận hành; chụp Airflow Grid và log run cụ thể, ghi timestamp/timezone và phạm vi. |
| Số bảng, record, completeness và uniqueness hiện tại | Đối chiếu DDL và publication với dữ liệu thật; chạy truy vấn read-only có scope ở Trino, ghi schema/snapshot/thời điểm và giới hạn tài nguyên. |
| Dung lượng Landing/Bronze/Silver/Gold | Xác định chi phí lưu trữ; thống kê file/prefix và snapshot metadata, phân biệt dữ liệu sống với snapshot cũ. |
| Thời gian từng DAG/job và tài nguyên | Đánh giá hiệu năng; ghi start/end từ Airflow, Spark UI và CPU/RAM/I/O cho phạm vi đầu vào cụ thể. |
| Độ trễ API, tải đồng thời, phiên bản browser | Bổ sung kiểm thử hiệu năng; đo có kiểm soát trên môi trường xác định, ghi percentile, cỡ mẫu, cache và filter; không suy từ test script. |
| Kết quả kiểm thử mới, pass/fail/skip | Gắn với commit và môi trường thực; chạy test phù hợp và lưu log nguyên vẹn. |
| Phạm vi cấp phép, nguồn và đơn vị Climate TRACE | Tránh diễn giải sai đại lượng; đối chiếu metadata nguồn/nhà cung cấp, lưu phiên bản và chứng cứ. |
| Ảnh giao diện và vận hành thực | Minh họa báo cáo; chụp từ môi trường có dữ liệu, che thông tin nhạy cảm và ghi ngày, scope, nguồn. |

Không tự thực hiện các phép đo có thể tốn tài nguyên hoặc thay đổi dữ liệu trong lần tổng hợp này.

## 11. Danh sách các hình ảnh minh chứng nên chụp

1. Sơ đồ kiến trúc thực tế Cloud → Local và đường đi dữ liệu, chú thích thành phần cloud chưa có source trong repo.
2. Docker Compose service đang healthy và phiên bản image; MinIO bucket/prefix, không lộ credential.
3. Airflow danh sách DAG, Grid/Graph của một run cụ thể và log manifest/hash/retry; ghi rõ run thành công hay thất bại.
4. Nessie catalog, Trino schema và truy vấn đếm có scope; chụp ID snapshot/release, không nhầm DDL với dữ liệu thực.
5. Spark UI của job CAMS và thống kê thời gian/tài nguyên, gắn batch và khoảng thời gian xử lý.
6. Dashboard User, Admin, chi tiết tỉnh, lịch AQI, trang phát thải; thể hiện bộ lọc, nguồn và trạng thái thiếu dữ liệu.
7. API docs và một response thực đã loại thông tin nhạy cảm, với tham số và status hiển thị.

## 12. Các điểm khác biệt hoặc chưa nhất quán giữa các module

- Supabase cloud collector không trong repo, trong khi local có adapter và lịch Airflow. Không thể suy ra tên Edge Function, cron hay bảng latest từ mã local (`docs/supabase/README.md`).
- Supabase collection hour UTC và ngày báo cáo Việt Nam khác nhau; daily rclone dùng 24 prefix UTC qua ranh giới ngày (`airflow/dags/supabase_daily_to_gold.py`).
- `AWS_CONNECTION_STRING` và `AWS_SECRET_KEY` là tên biến lịch sử cho kết nối Supabase/REST trong luồng này, khác credentials MinIO; không suy ra chúng là AWS thật (`docs/supabase/README.md`).
- `backend/app/repositories/parquet` và ETL còn tồn tại nhưng factory hiện chỉ chấp nhận Gold. Metadata nội suy trong ETL không chứng minh phép nội suy đã được thực hiện bởi Silver hay dữ liệu nguồn (`backend/app/repositories/factory.py`, `backend/app/etl/eac4.py`).
- AQI provider, VN_AQI tham chiếu và AQI model CAMS có semantics và eligibility khác nhau. Không gộp, đổi nhãn hoặc coi model instantaneous là quan trắc trạm (`docs/lakehouse/GOLD.md`).
- `silver_cams_to_gold` manual trigger mặc định reset CAMS; lịch daily Supabase thuộc channel provider. Không mô tả cả ba DAG là cùng lịch tự động (`airflow/dags/`).
- Nhãn User/Admin và endpoint admin không đồng nghĩa có xác thực/phân quyền; chưa thấy middleware/route auth trong mã đã kiểm tra (`backend/app/main.py`, `frontend/src/App.tsx`).
- DDL Gold và projection có nguồn tạo khác nhau; thứ tự vật lý cột ở một số bảng cũ có thể khác DDL, báo cáo preflight ghi tương thích theo tên/type (`reports/gold/airflow_readiness/VALIDATION.md`).
- Báo cáo 31/10 nói chưa chạy full production reset trong lần nghiệm thu đó; audit 01/11 mô tả dữ liệu full về sau. Đây là các mốc khác nhau, không được gộp thành cùng một lần chạy; kiểm tra artifacts và hiện trạng trước khi kết luận.
