# Chạy dự án từ đầu

Tất cả lệnh chạy từ thư mục gốc repo. Pipeline:
Landing → Bronze → Silver nguồn → Silver chuẩn hóa → Gold → Publication → API → Dashboard.
Nếu đã có lakehouse và publication, chuyển thẳng sang [chạy dashboard](RUN_DASHBOARD.md).

## 1. Chuẩn bị môi trường và dữ liệu

Cần Docker Engine/Compose, Python 3.12 và Node.js tương thích với Vite trong
`frontend/package-lock.json` (có thể dùng Node 22.12 trở lên thuộc nhánh 22).
Docker chạy Spark; Python trên host chạy API và các công cụ vận hành.

Với checkout mới:

```bash
cp .env.example .env
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

Nếu đã có `.env`/venv, dùng lại. Điền các credential còn trống trong `.env`;
không commit file này. Auth/Live tham khảo `backend/.env.live.example`.
`GOLD_TRINO_URI` trên host mặc định là `http://127.0.0.1:8083`; đổi theo
`TRINO_PORT` khi dùng cổng khác.

Đưa bộ nguồn vào đúng các đường dẫn trong [DATA.md](DATA.md). Git không chứa
các file GRIB/CSV/JSON lớn. Tạo thư mục staging/log nếu checkout mới còn thiếu:

```bash
mkdir -p data/supabase-sync/daily airflow/logs airflow/plugins
./scripts/lakehouse-preflight.sh
```

Preflight kiểm tra cấu hình, quyền đọc source/mount, cổng và tối thiểu 15 GiB
trống cho lượt chạy giới hạn. Đây không phải dung lượng đủ cho toàn lịch sử.
Tool inventory/ETL trên host có thể cần thêm `backend/requirements-etl.txt`
và thư viện hệ thống tương ứng.

Kiểm checkpoint nguồn đã niêm phong, nếu đang dùng bộ nguồn tương ứng:

```bash
python3 scripts/verify_landing_sources.py
```

Checkpoint hiện được lập trước lần CAMS tách theo năm. Nếu báo khác inventory,
đối chiếu nguồn và provenance rồi tạo checkpoint mới theo quy trình coverage
proof của script; không sửa hash hoặc bỏ qua lỗi để reset. Xem [DATA.md](DATA.md).

## 2. Bootstrap lakehouse

```bash
./scripts/lakehouse-bootstrap.sh
./scripts/lakehouse-status.sh
```

Bootstrap build/up Compose, khởi tạo/kiểm tra 30 bảng `aq_silver`/`aq_gold`,
kiểm Trino và import hai DAG. Các job nguồn tạo schema `silver` khi ingest.
Bootstrap chưa xử lý Landing hay publish dữ liệu.

Các địa chỉ mặc định theo `.env.example`:

| Dịch vụ | Địa chỉ |
| --- | --- |
| Airflow | http://localhost:8084 |
| Trino | http://localhost:8083 |
| MinIO Console | http://localhost:9001 |
| Spark Master UI | http://localhost:8081 |

Đăng nhập Airflow bằng `AIRFLOW_ADMIN_USER`/`AIRFLOW_ADMIN_PASSWORD` trong `.env`.
Đăng nhập MinIO bằng `MINIO_ROOT_USER`/`MINIO_ROOT_PASSWORD`.

## 3. Chạy Landing bằng Airflow

Trong Airflow, unpause `landing_batch_to_gold`, chọn Trigger DAG và nhập JSON.
Nên bắt đầu bằng khoảng ngắn để kiểm tra pipeline:

```json
{
  "gold": {
    "start_date": "2024-01-02",
    "end_date": "2024-01-03",
    "chunk_days": 1
  },
  "publish_gold": true
}
```

Khoảng ngày theo Việt Nam, có ngày đầu và không gồm ngày cuối. DAG luôn xử lý
cả năm dataset Landing; khoảng ngày giới hạn CAMS Bronze/Silver/Gold, không
giới hạn WAQI CSV hay emissions thành đúng một ngày. Chạy một ngày vẫn đọc và
kiểm tra các tệp CAMS năm cần thiết.

Cũng có thể chọn một tháng hoặc năm ở cấp trên cùng:

```json
{"period_type": "month", "year": 2024, "month": 2, "chunk_days": 14}
```

```json
{"period_type": "year", "year": 2024, "chunk_days": 14}
```

Không truyền đồng thời tháng/năm và ngày bắt đầu/kết thúc tự chọn.
`publish_gold: false` dừng sau Silver, không dựng Gold hay đổi pointer.

Chỉ khi cần backfill toàn bộ mới Trigger với `{}`. Mặc định hiện tại là
**2003-01-01 đến trước 2026-01-02**, chia **601 chunk**, 14 ngày/chunk.
Giới hạn chunk là 1–31 ngày. Đây là lượt chạy lớn, không phải bước kiểm tra nhanh.
Đã có lượt hai năm 2024–2025 publish thành công, nhưng chưa xác nhận toàn bộ
23 năm; một chunk từng OOM với driver 2 GiB và cần 4 GiB để phục hồi. Chưa có
benchmark trước/sau cùng dữ liệu để cam kết ETA hoặc mức cải thiện hiệu năng.

Theo dõi các nhóm Bronze/Silver, `publish_native_gold`,
`publish_cams_gold_chunks` và `validate_and_publish`. Khi lỗi, đọc log rồi
retry trong cùng DagRun; giữ snapshot/checkpoint và kiểm lease trước khi chạy
tiếp. Chi tiết publication/recovery nằm trong [PIPELINE.md](PIPELINE.md).

## 4. Xác minh publication

```bash
python3 scripts/verify_clean_rebuild.py \
  --compose docker-compose.yml --project air-quality-lakehouse \
  --output reports/rebuild-verification
backend/.venv/bin/python scripts/probe_rebuild_api.py \
  --trino http://127.0.0.1:8083 --state published \
  --output reports/rebuild-api.json
```

Đổi Trino URI nếu đổi cổng. Các công cụ này kiểm schema, snapshot pins và
contract phục vụ; không thay thế kiểm đủ dữ liệu cho mọi năm/nguồn.
API lịch sử cần publication đã activate, không chỉ các bảng có dữ liệu.

## 5. Khởi động API và dashboard

Terminal thứ nhất:

```bash
backend/.venv/bin/python scripts/serve_api.py --port 8000
```

Terminal thứ hai:

```bash
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Mở http://127.0.0.1:5173. Proxy `/api` tới backend cổng 8000.
Xem [RUN_DASHBOARD.md](RUN_DASHBOARD.md) để cấu hình Auth/Live, chọn trang,
kiểm kết nối và build giao diện.

## 6. Nạp dữ liệu API hằng ngày

Khi collector và cloud credentials sẵn sàng, cấu hình các biến `SUPABASE_S3_*`
và thông tin cloud cần bởi acquisition trong `.env`, rồi unpause
`supabase_daily_to_gold`. DAG chạy 00:30 Asia/Ho_Chi_Minh, catchup từ
`AIRFLOW_SUPABASE_START_DATE` đã cấu hình trước khi khởi động Airflow.

Có thể Trigger thủ công cho một ngày đã có finalized runs:

```json
{"business_date": "2026-11-05", "reconcile_days": 1}
```

DAG đọc finalized runs/raw objects từ Supabase, không bật collector gọi
WAQI/Ninjas. Không dùng `staged_root` trỏ vào raw lịch sử đã xóa. Thiếu run
WAQI hoặc inventory sai sẽ chặn publication; Ninjas có policy availability
riêng, không điền dữ liệu thiếu bằng 0.

## Reset local khi thực sự cần

Checkout mới không cần bước này. `down -v` xóa dữ liệu volume PostgreSQL,
MinIO, Nessie, catalog/snapshot và lịch sử Airflow. Trước khi chủ động reset,
phải xác minh nguồn/checkpoint còn tái tạo được dữ liệu và không có DAG/writer
đang chạy; không tự xóa lease `aq_active_build`.

```bash
python3 scripts/lakehouse_reset_plan.py > reports/pre-reset-plan.json
mkdir -p reports/pre-reset
docker compose exec -T postgres sh -c \
  'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
  > reports/pre-reset/postgres.sql
```

Sau khi đã kiểm kế hoạch và quyết định xóa volume:

```bash
docker compose down -v
./scripts/lakehouse-bootstrap.sh
```

Giữ dữ liệu host `data/landing`, cấu hình, contracts/references và checkpoint
trong `reports/`. Reset không bảo đảm lấy lại lịch sử API không còn nguồn.
