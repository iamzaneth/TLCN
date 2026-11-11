# Chạy CAMS Silver → Gold bằng Airflow

[Airflow](../../docs/airflow/daily-supabase-pipeline.md) · [Gold runbook](RUNBOOK.md)

DAG `silver_cams_to_gold` chỉ dùng Silver hiện có, không chạy lại
Landing/Bronze/Silver. Contract `cams-eac4-hourly-model-v2.json` tạo sáu nồng độ,
14 chỉ số môi trường và AQI mô hình sáu chất v2 trong facts riêng.

## Mặc định khi trigger rỗng

| Tham số | Mặc định |
| --- | --- |
| `schema` | `gold` |
| `dataset_id` | `5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f` |
| `reset_cams` | `true` |
| `chunk_days` | `14` |
| `start_date`, `end_date` | Tự phát hiện từ CAMS Silver `succeeded` |

**Trigger `{}` reset toàn bộ CAMS trong `gold`, rồi dựng lại toàn scope Silver.**
Đây là thao tác chạy dài và thay publication đang phục vụ. Ngày thực tế và số
chunk được tính lại từ Silver mỗi lần, không phải inventory cố định.

Reset dọn current CAMS rows/facts/marts/dimensions, serving rows và publication
registry/timeline/pointers tương ứng. WAQI/Climate TRACE native được giữ.
Ngay cả khi chọn scope ngày nhỏ, `reset_cams=true` vẫn dọn **toàn CAMS** trong
namespace trước khi dựng phần được chọn. Old CAMS publication không còn là
rollback target thông qua registry đã dọn. Reset không expire Iceberg snapshots
hoặc xóa files MinIO, nên không phải lệnh thu hồi dung lượng vật lý.

## Chạy một scope, giữ dữ liệu hiện có

Sau khi khởi động hạ tầng từ repository root:

```bash
docker compose exec -T airflow-scheduler airflow dags list-import-errors
docker compose exec -T airflow-scheduler airflow pools list
docker compose exec -T airflow-scheduler airflow dags unpause silver_cams_to_gold
docker compose exec -T airflow-scheduler airflow dags trigger silver_cams_to_gold \
  --conf '{"schema":"gold","reset_cams":false,"start_date":"2003-01-03","end_date":"2003-01-04","chunk_days":1}'
```

Ngày theo Việt Nam, end exclusive; chọn ngày thực có trong Silver. Nếu thử riêng,
dùng schema như `gold_test_cams_smoke_20261101` để tách publication. Có thể nhập
cùng JSON tại Airflow UI → `silver_cams_to_gold` → Trigger → Configuration.

## Chạy lại toàn scope và reset

Chỉ sau khi đã chọn đúng namespace và chủ động chấp nhận phạm vi reset, trigger
với `{}` hoặc cấu hình tương đương:

```json
{
  "schema": "gold",
  "reset_cams": true,
  "chunk_days": 14
}
```

Có thể xem kế hoạch reset bằng job mặc định dry-run:

```bash
docker compose exec -T spark-master /opt/spark/bin/spark-submit \
  --master 'local[1]' --driver-memory 2g \
  /opt/spark/work-dir/jobs/gold/reset_cams.py --schema gold
```

Không chạy host Spark writer cùng DAG. Pool `iceberg_writer` phải đúng một slot.

## Preflight và luồng chạy

```text
check_lakehouse_services → validate_run → verify_silver_inputs → choose_reset
  → reset_cams_current / keep_current → build_commands
  → publish_cams_gold_chunks → refresh_daily_serving
```

Preflight kiểm tra dataset hourly thật, 20 biến/unit/QC, scope từng chunk,
Airflow mapping limit, pool, khả năng đọc Spark/S3 và Gold physical schema trước
reset. Mỗi chunk giữ expected CAMS snapshot để tránh đọc lẫn input thay đổi.
Chunks chạy tuần tự, `local[1]`, driver 2 GiB. Job đọc halo và endpoint cho model;
ngày ở biên thiếu đầu vào vẫn giữ concentration và AQI NULL/reason đúng contract.

## Theo dõi và retry

Log reset có `CAMS_RESET_PLAN` / `CAMS_RESET_APPLIED`; chunks có `GOLD_PUBLISHED`
hoặc `GOLD_REPLAY`. Khi chunk lỗi, sửa nguyên nhân rồi Clear chunk lỗi và các
task downstream. Không Clear lại reset trừ khi muốn dọn toàn CAMS lần nữa;
nếu reset lại, các chunk đã dựng và refresh cũng cần chạy lại.

Sau khi DAG hoàn tất:

```bash
docker compose exec -T trino trino --execute 'SELECT method_version, count(*) AS slots, count(aqi) AS valid_slots FROM iceberg.gold.fact_model_aqi_hourly GROUP BY method_version'
docker compose exec -T trino trino --execute 'SELECT method_version, count(*) AS days, count(aqi) AS valid_days FROM iceberg.gold.fact_model_aqi_daily GROUP BY method_version'
docker compose exec -T trino trino --execute 'SELECT channel, timeline_id FROM iceberg.gold.gold_timeline_current'
```

Số đếm trực tiếp từ bảng có thể gồm nhiều release; dùng snapshot manifest/timeline
khi đánh giá dữ liệu đang phục vụ. `refresh_daily_serving` tối ưu concentration/
reference reads, không trộn model AQI vào reference marts.
