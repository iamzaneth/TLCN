# Chạy AQ Lakehouse từ đầu

Chạy các lệnh từ thư mục gốc repo. Giữ nguyên working tree hiện tại, dữ liệu
`data/landing`, file `.env`, `lakehouse/contracts`, `lakehouse/references` và
checkpoint còn lại trong `reports`. Docker reset không xóa các file host này.

## 1. Chuẩn bị môi trường

Cần Docker Engine/Compose, Python 3.12 và Node.js phù hợp `frontend/package.json`.
Với checkout mới, tạo `.env` từ `.env.example` và điền thông tin thật. Giữ `.env`
hiện có nếu đang rebuild máy này. Cấu hình Auth/Live theo `backend/.env.live.example`.
Không commit credential.

```bash
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

Nếu venv đã sẵn sàng thì dùng lại. Các công cụ inventory GRIB/ETL cần thêm
`backend/requirements-etl.txt` và thư viện hệ thống tương ứng; Spark chạy bằng
image Docker của repo.

## 2. Kiểm tra nguồn và trạng thái trước reset

```bash
./scripts/lakehouse-preflight.sh
python3 scripts/verify_landing_sources.py
python3 scripts/lakehouse_reset_plan.py > reports/pre-reset-plan.json
```

Checkpoint kiểm tra 3.414 file Landing tĩnh: CAMS, WAQI CSV lịch sử, emissions và
địa giới. Raw API WAQI/Ninjas đã được xóa theo yêu cầu; nguồn API được nạp lại
qua pipeline Supabase sau này. Thu thập mới không đảm bảo khôi phục lịch sử cũ.
Không còn yêu cầu thư mục `data/source-preservation` hay `data/landing/providers`.

Trước khi xóa volume, chờ DAG/Spark hoàn thành và kiểm tra lease `aq_active_build`.
Không tự xóa lease của một tác vụ còn chạy. Nếu cần giữ metadata/lịch sử Airflow,
sao lưu PostgreSQL trước:

```bash
mkdir -p reports/pre-reset
docker compose exec -T postgres sh -c   'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"'   > reports/pre-reset/postgres.sql
```

## 3. Reset và bootstrap Docker

Đây là bước phá hủy dữ liệu local trong PostgreSQL, MinIO và Nessie, gồm cả
catalog, snapshot và lịch sử Airflow. Chỉ chạy khi bạn đã quyết định reset.
Tên Compose mặc định của repo là `air-quality-lakehouse`.

```bash
docker compose down -v
./scripts/lakehouse-bootstrap.sh
```

Bootstrap đã gồm `up -d --build --wait`, khởi tạo/kiểm tra 30 bảng Iceberg,
Trino và import hai DAG. Nó chưa xử lý Landing hay chạy backfill.
Kiểm tra trạng thái bằng `./scripts/lakehouse-status.sh`.

## 4. Chạy toàn bộ Landing bằng DAG

Mở Airflow theo `AIRFLOW_PORT` trong `.env` (mẫu là `http://localhost:8084`).
Unpause `landing_batch_to_gold`, rồi Trigger với Configuration:

```json
{}
```

Mặc định nạp toàn bộ geography, WAQI CSV lịch sử, emissions và CAMS trong khoảng
**2003-01-01 đến trước 2026-01-02**, chia **601 chunk**, tối đa **14 ngày/chunk**.
Mode mặc định `incremental` vẫn nạp đầy đủ trên catalog mới rỗng. Tất cả scope
phải thành công trước khi validate/publish một manifest có 28 data snapshot pins.

Đây là backfill toàn lịch sử. Kiểm thử thực tế trước đây mới bao phủ các khoảng
nhỏ và tháng nhuận, chưa chạy trọn 23 năm. Dự trù ban đầu 100–250 GiB trống và
kiểm tra tài nguyên khi chạy; thời gian có thể kéo dài và chưa có ETA đảm bảo.

Có thể chạy một ngày trước bằng cấu hình rõ ràng:

```json
{
  "sources": ["geography", "waqi", "emissions", "cams"],
  "start_date": "2003-01-02",
  "end_date": "2003-01-03",
  "chunk_days": 1,
  "publish_gold": true
}
```

Nếu task lỗi, kiểm tra log, nguồn và lease; retry task trong cùng DagRun để giữ
build identity. Giữ snapshot/checkpoint, không kích hoạt candidate chưa hoàn tất.
Xem [phục hồi](operations/RECOVERY_AND_ROLLBACK.md).

## 5. Kiểm tra publication

Sau khi DAG thành công:

```bash
python3 scripts/verify_clean_rebuild.py   --compose docker-compose.yml --project air-quality-lakehouse   --output reports/rebuild-verification
backend/.venv/bin/python scripts/probe_rebuild_api.py   --trino http://127.0.0.1:8083 --state published   --output reports/rebuild-api.json
```

Dùng Trino URI theo `.env` nếu đổi cổng. Trước publication đầu tiên, historical
API trả trạng thái chưa khởi tạo; không tự thay bằng dữ liệu giả.

## 6. Khởi động API và Dashboard

Hai ứng dụng này chạy trên host, tách khỏi Compose. Backend mặc định đọc `.env`
ở gốc repo; đặt `GOLD_TRINO_URI` và các biến Supabase tại đây hoặc qua biến môi
trường. Dùng `TLCN_ENV_FILE` nếu muốn chỉ định file cấu hình khác.

Terminal thứ nhất:

```bash
backend/.venv/bin/python scripts/serve_api.py --port 8000
```

Terminal thứ hai:

```bash
npm --prefix frontend run dev -- --host 127.0.0.1
```

Mở địa chỉ Vite in ra. Proxy `/api` mặc định tới `http://127.0.0.1:8000`;
đổi `API_PROXY_TARGET` khi dùng backend ở địa chỉ khác. Auth/Live cần cấu hình
Supabase thật; lịch sử đọc publication qua Trino.

## 7. Nạp dữ liệu API

Khi Landing đã publish và collector/cloud credentials sẵn sàng, unpause
`supabase_daily_to_gold`. DAG chạy 00:30 Asia/Ho_Chi_Minh, có catchup từ ngày
`AIRFLOW_SUPABASE_START_DATE` cấu hình trước khi khởi động Airflow.

DAG đọc finalized collection runs và raw objects từ Supabase. Nó không trực tiếp
bật collector gọi WAQI/Ninjas. Dùng luồng acquisition bình thường, không truyền
`staged_root` trỏ vào tập raw cũ đã xóa. WAQI bắt buộc có nguồn hợp lệ; Ninjas
vắng nguồn được xử lý theo policy hỗ trợ, không thay NULL bằng 0 hay forward-fill.

## Kiểm thử khi phát triển

```bash
backend/.venv/bin/python scripts/run_live_database_tests.py   --junitxml reports/python-tests.xml
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix frontend run test:e2e
```

Python runner tạo PostgreSQL test tạm riêng và tự dọn. Browser tests dùng một số
fixture Auth/Live; kết quả này không xác nhận dịch vụ cloud thật.
