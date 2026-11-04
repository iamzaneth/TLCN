# Supabase và đồng bộ dữ liệu cloud

[Danh mục tài liệu](../README.md) · [Airflow daily](../airflow/daily-supabase-pipeline.md)

Supabase là nguồn operational cho WAQI live và API Ninjas. Luồng local hiện có
đọc `public.collection_runs` để chọn lượt thu thập hợp lệ, kiểm tra manifest và
SHA-256, rồi đồng bộ raw objects qua Bronze/Silver trước khi publish provider
Gold. Mã triển khai Edge Functions/Cron/SQL collector cloud không nằm trong repo;
hướng dẫn này mô tả hợp đồng mà các jobs local đang sử dụng.

## Hợp đồng đầu vào

`collection_runs` cung cấp `run_id`, `source`, `scheduled_hour_utc`,
`attempt_number`, `status`, số record expected/successful/failed,
`manifest_object_path` và `manifest_sha256`. Job chọn attempt hợp lệ trạng thái
`succeeded` hoặc `partial`, kiểm tra manifest khớp run và hash raw payloads.

Storage bucket mặc định `raw-api`, object path:

```text
<source>/<YYYY>/<MM>/<DD>/<HH>/<collection_run_id>/manifest.json
<source>/<YYYY>/<MM>/<DD>/<HH>/<collection_run_id>/<target>.raw.json
```

`source` là `waqi` hoặc `api_ninjas`. Prefix giờ là UTC; một ngày Việt Nam đi qua
hai ngày UTC. Rclone nhận đúng 24 prefix trong daily window, không copy cả một
folder ngày UTC.

```text
Supabase DB + Storage → rclone staging → MinIO Bronze → Iceberg Silver
                                                        ↓
                                      Gold provider_air_quality → Trino/API
```

Staging host ở `data/supabase-sync/<source>/<batch_id>/`; task Spark nhận
`--staging-root`. Nếu chạy Bronze thủ công không staging, code có fallback
Storage REST và cần service-role key.

## Cấu hình

Bổ sung `.env` tại repository root. Các giá trị dưới là placeholder:

```dotenv
AWS_CONNECTION_STRING=jdbc:postgresql://<pooler-host>:5432/postgres?user=postgres.<project-ref>&password=<url-encoded-password>
AWS_SECRET_KEY=<supabase-service-role-key-for-rest-fallback>
SUPABASE_S3_ENDPOINT=https://<project-ref>.storage.supabase.co/storage/v1/s3
SUPABASE_S3_REGION=<storage-region>
SUPABASE_S3_ACCESS_KEY_ID=<s3-access-key>
SUPABASE_S3_SECRET_ACCESS_KEY=<s3-secret-key>
SUPABASE_S3_BUCKET=raw-api
AIRFLOW_SUPABASE_START_DATE=2026-10-27
AIRFLOW_SUPABASE_MAX_MISSING_HOURS=23
RCLONE_TRANSFERS=8
RCLONE_CHECKERS=16
RCLONE_RETRIES=5
RCLONE_LOW_LEVEL_RETRIES=10
RCLONE_CONNECT_TIMEOUT=15s
RCLONE_IO_TIMEOUT=5m
LAKEHOUSE_DATA_USER=1000:1000
```

`AWS_CONNECTION_STRING` là JDBC Supabase, không phải MinIO/AWS endpoint.
`AWS_SECRET_KEY` là service-role cho REST fallback. Rclone dùng bộ S3 access
key riêng của Supabase Storage. Không thay chúng bằng `MINIO_ROOT_*`.
JDBC username hiện phải có dạng `postgres.<project-ref>` để code derive project.
Đặt `LAKEHOUSE_DATA_USER` theo UID/GID chủ thư mục staging trên máy thực tế.

Audit gate cho phép thiếu tối đa `AIRFLOW_SUPABASE_MAX_MISSING_HOURS` mỗi source
trong 24 giờ (0–23, mặc định 23). Đặt 0 nếu cần đủ 24 giờ eligible; `partial`
vẫn là eligible nhưng được báo riêng. Giờ thiếu được giữ thiếu, không sinh record.

## Chạy

Từ repository root, sau khi chuẩn bị hạ tầng và cấu hình cloud:

```bash
mkdir -p data/supabase-sync
export LAKEHOUSE_DATA_USER="$(id -u):$(id -g)"
docker compose config --quiet
docker compose up -d --build airflow-webserver airflow-scheduler docker-proxy
docker compose exec -T airflow-scheduler airflow dags list-import-errors
docker compose exec -T airflow-scheduler airflow dags unpause supabase_daily_to_gold
```

DAG chạy 00:30 giờ Việt Nam, xử lý ngày trước đó, `catchup=True`. Chọn start date
phù hợp dữ liệu cloud trước khi unpause. Batch IDs derive từ source/window; retry
cùng ngày giữ identity. Xem Grid/Graph và log audit/rclone/Bronze/Silver/Gold.

```bash
docker compose exec -T airflow-scheduler airflow dags list-runs -d supabase_daily_to_gold
docker compose logs --tail=100 airflow-scheduler
```

## Semantics dữ liệu đầu ra

WAQI live giữ AQI/IAQI của provider tại station, cùng actual observation clock.
API Ninjas giữ city proxy và scheduled/collection clocks; actual observation
time không biết giữ NULL. Không giả định snapshot là hourly mean hoặc đại diện
cho toàn tỉnh. Provider AQI vào `provider_air_quality`, không được relabel
computed VN_AQI. Concentration onboarding vẫn phải đáp ứng source/unit/time và
spatial contracts riêng.

Chi tiết schema: [Silver](../../lakehouse/silver/README.md),
[Gold](../lakehouse/GOLD.md). Retry một task cần giữ DagRun và batch; không đổi
secret giữa lúc daily run đang chạy.

## Live serving and Realtime

The frontend now has an independent operational Live mode. See
[Live monitoring](../dashboard/live-monitoring.md) for the audited schema,
transactional notification migration, RLS, source semantics and setup.
The reviewed migration under `supabase/migrations/` has now been applied to the
configured cloud project; existing operational grants are preserved. Existing Gold processing remains
unchanged.

## Bảo trì điểm đại diện API Ninjas

Collector đọc query point từ catalog operational; cấu hình versioned nằm trong
`supabase/config/proxy-query-points-v2.json`. Kiểm tra mã tỉnh chuẩn và tọa độ bằng
GeoJSON hiện hành trước khi cập nhật. Không dùng độ lệch tọa độ hay centroid để
bỏ qua kiểm tra polygon. Snapshot mới phải có manifest/hash hợp lệ trước khi
được tính vào lớp Live; manifest và snapshot cũ không bị viết lại.

Cập nhật cấu hình cloud là thao tác migration riêng bằng quyền vận hành phù hợp,
không phải một bước của test ứng dụng. Sao lưu catalog và function definition,
giữ manifest/snapshot lịch sử, rồi kiểm chứng collection mới bằng API/audit hiện
hành. Các script incident dùng một lần đã được bỏ. Private backup/receipt cũ trong
`.local/` vẫn được giữ cho truy vết và khôi phục, không phải output test để xóa.

Migration `202611040002_api_ninjas_configuration_retry.sql` cho phép attempt mới
khi catalog `updated_at_utc` mới hơn thời điểm bắt đầu run thành công gần nhất.
Sau collection thành công với cấu hình không đổi, claim tiếp tục trả
`already_succeeded`; advisory lock và running-run guard ngăn chạy trùng. Giữ
function owner/grants, không sửa trạng thái run đã hoàn tất, không backdate hoặc
copy observation cũ để tạo coverage. Không gọi collector chỉ để tái tạo báo cáo.
