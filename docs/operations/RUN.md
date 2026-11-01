# Chạy dự án và pipeline Lakehouse

[Danh mục tài liệu](../README.md) · [Dashboard FE/BE](../dashboard/run-dashboard.md)

Các lệnh dưới đây dùng Bash tại repository root. Chạy tuần tự các Spark writers;
pool Airflow không khóa host runner. Không chạy pipeline thủ công cùng lúc với
DAG đang ghi Silver/Gold.

## 1. Chuẩn bị

Cần Docker Compose v2, Python 3.12 và Node.js 24. Chuẩn bị thư mục bind mount:

```bash
mkdir -p data/landing data/supabase-sync airflow/logs
export LAKEHOUSE_DATA_USER="$(id -u):$(id -g)"
```

Tạo hoặc cập nhật `.env` ở repository root. Ví dụ cấu hình local, thay các giá
trị mật khẩu trước khi dùng:

```dotenv
POSTGRES_USER=airflow
POSTGRES_PASSWORD=change-me-postgres
POSTGRES_DB=airflow
AIRFLOW_ADMIN_USER=admin
AIRFLOW_ADMIN_PASSWORD=change-me-airflow
AIRFLOW_ADMIN_EMAIL=admin@example.com
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=change-me-minio
AIRFLOW_PORT=8080
SPARK_MASTER_UI_PORT=8081
SPARK_WORKER_UI_PORT=8082
MINIO_API_PORT=9000
MINIO_CONSOLE_PORT=9001
NESSIE_PORT=19120
TRINO_PORT=8083
AWS_REGION=us-east-1
AWS_DEFAULT_REGION=us-east-1
AWS_CONNECTION_STRING=
AWS_SECRET_KEY=
```

`AWS_CONNECTION_STRING` và `AWS_SECRET_KEY` là tên biến legacy cho JDBC/credential
Supabase trong code hiện tại; có thể để trống khi chỉ chạy Landing/CAMS.
Cấu hình cloud bổ sung nằm trong [Supabase](../supabase/README.md).
Không commit `.env` hoặc đưa credential vào lệnh trigger/log.

Compose dùng `${PWD}` cho named bind volumes Airflow, vì vậy chạy từ repository
root. Dữ liệu nguồn đặt đúng các đường dẫn trong
[từ điển dữ liệu](../data/data-dictionary.md); thư mục rỗng không đủ để chạy ETL.

## 2. Khởi động và kiểm tra hạ tầng

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps -a

docker compose exec -T trino trino --execute 'SHOW CATALOGS'
docker compose exec -T trino trino --execute 'SHOW SCHEMAS FROM iceberg'
docker compose exec -T spark-master /opt/spark/bin/spark-submit \
  --master 'local[1]' /opt/spark/work-dir/jobs/smoke_test.py
```

`airflow-init` và `minio-init` là service chạy một lần; `Exited (0)` là bình
thường. MinIO init tạo bucket `lakehouse`. Airflow init migrate metadata, tạo
admin và hai pool `bronze_sync=2`, `iceberg_writer=1`.

| Dịch vụ | URL mặc định |
| --- | --- |
| Airflow | http://localhost:8080 |
| Spark Master UI | http://localhost:8081 |
| Spark Worker UI | http://localhost:8082 |
| Trino | http://localhost:8083 |
| MinIO API / Console | http://localhost:9000 / http://localhost:9001 |
| Nessie API | http://localhost:19120/api/v2/config |

Các cổng theo `.env`; Spark master còn mở cổng 7077. Tài khoản Airflow và MinIO
lấy từ `.env`.

```bash
docker compose logs --tail=100 airflow-scheduler trino spark-master
```

## 3. Chạy pipeline

Có thể dùng Airflow hoặc chạy từng lớp thủ công. Airflow có ba DAG:

| DAG | Công việc | Mặc định cần chú ý |
| --- | --- | --- |
| `landing_batch_to_gold` | Năm dataset Landing → Bronze → Silver → Gold | Trigger rỗng xử lý toàn archive, Gold `[2003-01-01, 2026-01-02)` theo lô 14 ngày |
| `silver_cams_to_gold` | CAMS Silver có sẵn → Gold | Trigger rỗng reset toàn CAMS trong `gold`, tự phát hiện toàn scope Silver |
| `supabase_daily_to_gold` | Đồng bộ WAQI/API Ninjas → provider Gold | 00:30 giờ Việt Nam, catchup từ ngày cấu hình |

Xem [Airflow](../airflow/daily-supabase-pipeline.md) trước khi trigger. Dùng
`publish_gold=false` khi chỉ cần Landing → Silver. Nếu Silver đã sẵn, chọn DAG
CAMS với `reset_cams=false` và scope cụ thể để thêm release mà không reset.

### Landing → Bronze

Giữ cùng hai biến sau cho toàn bộ lượt chạy và khi retry. Nếu tiếp tục batch cũ,
đặt lại đúng ngày và ID ban đầu:

```bash
ingestion_date=$(date -u +%F)
batch_id="raw-$(date -u +%Y%m%dT%H%M%SZ)"

for dataset in \
  reference/vietnam_administrative_divisions \
  reference/vietnamese-provinces-database \
  waqi/historical \
  climate_trace/climate_trace_vietnam \
  CAMS/EAC4
do
  docker compose exec -T spark-master /opt/spark/bin/spark-submit \
    --master 'local[1]' --driver-memory 512m \
    /opt/spark/work-dir/jobs/bronze/landing_to_bronze.py \
    --dataset "$dataset" --batch-id "$batch_id" --ingestion-date "$ingestion_date" || break
done
```

Chỉ chạy bước tiếp theo khi các batch cần dùng có manifest hoàn tất. Bronze giữ
nguyên bytes, tên file và SHA-256; xem [mô tả Bronze](../lakehouse/landing-to-bronze.md).

### Bronze → Silver

Định nghĩa helper trong cùng terminal để các lệnh dùng chung Spark config:

```bash
silver_submit() {
  docker compose exec -T spark-master /opt/spark/bin/spark-submit \
    --master 'local[1]' --driver-memory 2g \
    --conf spark.sql.shuffle.partitions=4 \
    --py-files /opt/spark/work-dir/jobs/silver/common.py,/opt/spark/work-dir/jobs/silver/cams_physics.py \
    "/opt/spark/work-dir/jobs/silver/$1" --bronze-path \
    "s3a://lakehouse/bronze/$2/ingestion_date=$ingestion_date/batch_id=$batch_id"
}

silver_submit admin_bronze_to_silver.py reference/vietnam_administrative_divisions
silver_submit admin_bronze_to_silver.py reference/vietnamese-provinces-database
silver_submit waqi_bronze_to_silver.py waqi/historical
silver_submit climate_trace_bronze_to_silver.py climate_trace/climate_trace_vietnam
silver_submit cams_bronze_to_silver.py cams/eac4
```

Chạy từng lệnh và xử lý lỗi trước khi tiếp tục. CAMS pipeline `4.1.0` mặc định
`EAC4-hourly-v1`, cần đủ 20 biến GRIB đồng bộ và dung lượng tạm cho batch nguồn.
Ngày bắt đầu/kết thúc Gold không giới hạn lượng dữ liệu job Silver này đọc.
Không đổi đơn vị lần nữa trên `cams_cube_standard`.

```bash
docker compose exec -T trino trino --execute "SELECT d.source_system, d.dataset_name, d.source_version, r.status, r.input_rows, r.output_rows, r.error_message FROM iceberg.silver.ingestion_run r JOIN iceberg.silver.dataset d ON r.dataset_id = d.dataset_id WHERE r.bronze_batch_id = '$batch_id' ORDER BY d.dataset_name, r.started_at DESC"

docker compose exec -T trino trino --execute "SELECT d.dataset_name, q.rule_id, q.severity, count(*) AS issues FROM iceberg.silver.data_quality_issue q JOIN iceberg.silver.ingestion_run r ON q.ingestion_run_id = r.run_id JOIN iceberg.silver.dataset d ON q.dataset_id = d.dataset_id WHERE r.bronze_batch_id = '$batch_id' GROUP BY d.dataset_name, q.rule_id, q.severity"
```

Gold chỉ nhận input có Silver run `succeeded`. Retry cùng batch/version bỏ qua
run đã thành công; dữ liệu ghi dở trong run lỗi chưa phải input hợp lệ.

### Silver → Gold

Tra dataset CAMS thực tế trước khi chạy:

```bash
docker compose exec -T trino trino --execute "SELECT dataset_id, source_version FROM iceberg.silver.dataset WHERE source_system = 'cams' AND source_version = 'EAC4-hourly-v1'"
```

Với identity `cams/eac4/EAC4-hourly-v1`, ID hiện được cấu hình trong DAG là:

```bash
cams_dataset_id=5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f

python3 scripts/run_gold.py \
  --schema gold --channel air_quality --dataset-id "$cams_dataset_id" \
  --contract /opt/spark/work-dir/lakehouse/gold/contracts/cams-eac4-hourly-model-v2.json \
  --start-date 2003-01-03 --end-date 2003-01-04 --chunk-days 1
```

Đây là ví dụ một ngày; thay bằng scope thực có trong Silver. Runner chỉ cần
Python trên host và Docker, dùng `local[1]`, driver 2 GiB trong container; log
nằm dưới `reports/gold/`. Ngày là lịch Việt Nam, **end exclusive**. Ví dụ trên
ứng với `[2003-01-02T17:00Z, 2003-01-03T17:00Z)`. AQI mô hình còn đọc halo 11 giờ
trước scope và endpoint ở cuối scope. Thiếu đầu vào giữ NULL/reason phù hợp.

Backfill dài dùng cùng lệnh, tăng khoảng ngày và chọn `--chunk-days 7` hoặc 14.
CLI nhận 1–31 ngày/lô, nhưng giới hạn số row còn phụ thuộc nguồn và halo; giảm
lô khi gặp collect guard. Host runner không reset Gold.

Tạo nhánh native sau khi WAQI historical và Climate TRACE Silver đều có run
thành công; geography CAMS cần hai dataset tham chiếu hành chính:

```bash
docker compose exec -T spark-master /opt/spark/bin/spark-submit \
  --master 'local[1]' --driver-memory 2g \
  /opt/spark/work-dir/jobs/gold/native_sources.py --schema gold
```

Refresh daily serving sau khi publish các scope cần dùng:

```bash
docker compose exec -T spark-master /opt/spark/bin/spark-submit \
  --master 'local[1]' --driver-memory 2g \
  /opt/spark/work-dir/jobs/gold/historical_projection.py \
  --schema gold --channel air_quality
```

Projection là đường đọc tối ưu cho concentration/reference marts; model AQI có
facts riêng. Replay, correction, withdrawal và rollback xem
[Gold runbook](../../lakehouse/gold/RUNBOOK.md).

### Runner kiểm kê và checkpoint

`scripts/run_medallion.py` khám phá Landing, tạo inventory/checkpoint và gọi các
job hiện có. Mặc định chỉ kiểm kê; `--execute` mới ghi dữ liệu:

Runner inventory import các thư viện ETL, nên dùng virtualenv đã cài đủ:

```bash
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-etl.txt
backend/.venv/bin/python scripts/run_medallion.py --help
backend/.venv/bin/python scripts/run_medallion.py
backend/.venv/bin/python scripts/run_medallion.py --execute \
  --dataset reference/vietnam_administrative_divisions \
  --dataset reference/vietnamese-provinces-database
```

CAMS đầy đủ cần `--include-full-cams`; `--cams-pilot` dùng validation dataset và
Gold test namespace. `--gold-schema` mặc định là `gold_test_medallion_runner`.
Không dùng pilot làm nguồn dashboard production. Giữ checkpoint để retry tái
sử dụng Bronze date/batch bất biến. Runner này và `run_gold.py` có lock riêng;
vẫn cần tự bảo đảm chỉ một writer.

## 4. Chạy dashboard

Sau khi Gold có publication, cài và chạy FE/BE theo
[hướng dẫn dashboard](../dashboard/run-dashboard.md). Không cần xuất Parquet.

## 5. Kiểm tra và dừng

```bash
docker compose exec -T trino trino --execute 'SELECT channel, release_id FROM iceberg.gold.gold_current_release'
docker compose exec -T trino trino --execute 'SELECT channel, timeline_id FROM iceberg.gold.gold_timeline_current'
docker compose down
```

`down` giữ dữ liệu trong volumes. `docker compose down -v` xóa volumes, gồm
MinIO, Nessie và PostgreSQL; chỉ dùng khi chủ động muốn hủy toàn bộ trạng thái
local. Các lệnh kiểm thử phát triển nằm trong [scripts README](../../scripts/README.md).
