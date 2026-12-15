# Tổng hợp lệnh chạy dự án AQ Lakehouse

Tất cả lệnh Bash dưới đây chạy từ **thư mục gốc repo** có `docker-compose.yml`.
Chọn phần phù hợp, không chạy toàn bộ tài liệu như một script. Các ngày trong
ví dụ là ngày mẫu; thay bằng khoảng có dữ liệu của bạn. Placeholder viết HOA
như `PRIOR_PUBLICATION_ID` phải được thay bằng giá trị thực.

Pipeline: Landing → Bronze → Silver → Gold → Publication → API → Dashboard.
Nếu đã có Lakehouse và publication hợp lệ, chỉ cần phần 3 và 5.

## Mục lục

1. [Cài đặt lần đầu](#1-cài-đặt-lần-đầu)
2. [Bootstrap Lakehouse](#2-bootstrap-lakehouse)
3. [Bật, xem log và dừng dịch vụ](#3-bật-xem-log-và-dừng-dịch-vụ)
4. [Nạp dữ liệu bằng Airflow](#4-nạp-dữ-liệu-bằng-airflow)
5. [Chạy backend, frontend và chatbot](#5-chạy-backend-frontend-và-chatbot)
6. [Kiểm tra API, schema và publication](#6-kiểm-tra-api-schema-và-publication)
7. [Kiểm thử và build](#7-kiểm-thử-và-build)
8. [Migration Gold và rollback](#8-migration-gold-và-rollback)
9. [Công cụ vận hành bổ sung](#9-công-cụ-vận-hành-bổ-sung)
10. [Benchmark](#10-benchmark)
11. [Backup và reset local](#11-backup-và-reset-local)

## 1. Cài đặt lần đầu

Cần Docker Engine/Compose, Python 3.12 và Node.js tương thích với phiên bản
Vite trong `frontend/package-lock.json`; hướng dẫn hiện tại dùng Node 22.12+
thuộc nhánh 22. Spark chạy trong Docker, API và Vite chạy trên host.

```bash
docker --version
docker compose version
python3 --version
node --version
npm --version

# Chỉ tạo .env nếu chưa có, giữ cấu hình hiện tại nếu đã tồn tại.
test -f .env || cp .env.example .env
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
mkdir -p data/supabase-sync/daily airflow/logs airflow/plugins reports
```

Điền credential còn trống trong `.env`, tham khảo thêm `backend/.env.live.example`.
Không commit credential. Backend mặc định đọc `.env` gốc; biến môi trường
process được ưu tiên, `TLCN_ENV_FILE` cho phép chọn file cấu hình khác.

Đặt dữ liệu nguồn tại:

| Nguồn | Thư mục |
| --- | --- |
| CAMS EAC4 | `data/landing/CAMS/EAC4/{biến}/{năm}.grib` |
| WAQI CSV | `data/landing/waqi/historical/` |
| Climate TRACE | `data/landing/climate_trace/climate_trace_vietnam/` |
| Hành chính | `data/landing/reference/vietnam_administrative_divisions/` |
| Ranh giới | `data/landing/reference/vietnamese-provinces-database/` |

Các tệp lớn không có trong Git. API WAQI/Ninjas được daily DAG lấy từ Supabase,
không giả định raw API lịch sử còn nằm trong Landing.

Công cụ ETL trên host có thể cần thêm dependency và thư viện hệ thống ecCodes:

```bash
backend/.venv/bin/python -m pip install -r backend/requirements-etl.txt
```

Nếu dùng `uv`, có thể thay bước tạo venv/cài requirements bằng:

```bash
UV_CACHE_DIR=/tmp/tlcn-uv uv sync --project backend
```

Repo hiện chưa có `backend/uv.lock`; lệnh này có thể tạo lockfile mới.

## 2. Bootstrap Lakehouse

```bash
./scripts/lakehouse-preflight.sh
backend/.venv/bin/python scripts/verify_landing_sources.py
./scripts/lakehouse-bootstrap.sh
./scripts/lakehouse-status.sh
```

Preflight cần nguồn/mount đọc được, cổng khả dụng và ít nhất 15 GiB trống cho
lượt chạy giới hạn. Checkpoint nguồn hiện có được lập trước khi CAMS tách theo
năm; nếu checksum/inventory khác, đối chiếu provenance theo `docs/DATA.md`
trước khi tiếp tục. Không tự sửa hash để bỏ qua lỗi xác minh.

Bootstrap build/up stack, khởi tạo hoặc kiểm tra 30 bảng canonical
`aq_silver`/`aq_gold`, kiểm tra Trino và hai DAG. Bootstrap chưa xử lý nguồn
hay tạo publication dữ liệu. Silver theo nguồn được tạo khi ingest.

| Dịch vụ | URL mặc định |
| --- | --- |
| Airflow | http://localhost:8084 |
| Trino | http://localhost:8083 |
| MinIO Console | http://localhost:9001 |
| Spark Master UI | http://localhost:8081 |
| Spark Worker UI | http://localhost:8082 |

Cổng thực tế theo `.env`. Tài khoản Airflow lấy từ `AIRFLOW_ADMIN_*`, MinIO
lấy từ `MINIO_ROOT_USER`/`MINIO_ROOT_PASSWORD`.

## 3. Bật, xem log và dừng dịch vụ

Với stack đã bootstrap:

```bash
docker compose up -d --wait
docker compose ps --all
./scripts/lakehouse-status.sh

# Theo dõi log; Ctrl+C chỉ dừng theo dõi.
docker compose logs -f --tail 100
docker compose logs -f --tail 100 airflow-scheduler airflow-webserver
docker compose logs -f --tail 100 spark-master spark-worker trino
```

Khi cần build lại image sau thay đổi Docker/dependency:

```bash
docker compose up -d --build --wait --wait-timeout 300
```

Dừng sau khi các DAG/job đã kết thúc:

```bash
docker compose stop
```

Hoặc gỡ container/network và giữ named volume:

```bash
docker compose down
```

Không thêm `-v` vào lệnh dừng thông thường; xem phần 11 nếu chủ động reset.

## 4. Nạp dữ liệu bằng Airflow

### 4.1. Kiểm tra DAG và lượt chạy

```bash
docker compose exec -T airflow-scheduler airflow dags list
docker compose exec -T airflow-scheduler airflow dags list-import-errors
docker compose exec -T airflow-scheduler airflow dags list-runs -d landing_batch_to_gold
docker compose exec -T airflow-scheduler airflow dags list-runs -d supabase_daily_to_gold
```

Hai DAG lịch sử là `landing_batch_to_gold` (thủ công) và
`supabase_daily_to_gold` (00:30 Asia/Ho_Chi_Minh, catchup bật).

### 4.2. Landing → Gold: khoảng ngắn

```bash
docker compose exec -T airflow-scheduler airflow dags unpause landing_batch_to_gold
docker compose exec -T airflow-scheduler airflow dags trigger \
  --conf '{"gold":{"start_date":"2024-01-02","end_date":"2024-01-03","chunk_days":1},"publish_gold":true}' \
  landing_batch_to_gold
```

Khoảng ngày theo Việt Nam, có ngày đầu, không gồm ngày cuối. DAG xử lý cả năm
dataset Landing; khoảng ngày giới hạn CAMS, không giới hạn WAQI CSV/emissions
thành đúng một ngày. Một ngày vẫn có thể phải đọc tệp CAMS năm tương ứng.

Chọn **một** trong các cách thay thế sau nếu cần khoảng lớn hơn:

```bash
# Một tháng.
docker compose exec -T airflow-scheduler airflow dags trigger \
  --conf '{"period_type":"month","year":2024,"month":2,"chunk_days":14}' \
  landing_batch_to_gold

# Một năm.
docker compose exec -T airflow-scheduler airflow dags trigger \
  --conf '{"period_type":"year","year":2024,"chunk_days":14}' \
  landing_batch_to_gold

# Chỉ đến Silver, không dựng Gold hoặc đổi publication pointer.
docker compose exec -T airflow-scheduler airflow dags trigger \
  --conf '{"gold":{"start_date":"2024-01-02","end_date":"2024-01-03","chunk_days":1},"publish_gold":false}' \
  landing_batch_to_gold
```

Không kết hợp cấu hình tháng/năm với start/end tự chọn. `chunk_days` từ 1–31.

**Backfill toàn lịch sử — chỉ dùng khi đã chủ động chọn chạy lớn:**

```bash
docker compose exec -T airflow-scheduler airflow dags trigger \
  --conf '{}' landing_batch_to_gold
```

Cấu hình rỗng hiện mặc định 2003-01-01 đến trước 2026-01-02, 14 ngày/chunk,
601 chunk. Đây không phải lệnh chạy thử; chưa xác nhận hoàn tất toàn bộ 23 năm.

### 4.3. API Supabase → Gold

Điền cấu hình cloud và `SUPABASE_S3_*` trước. `AIRFLOW_SUPABASE_START_DATE`
quyết định mốc catchup, cần cấu hình trước khi khởi động Airflow. Unpause có
thể lập lịch nhiều ngày từ mốc đó.

```bash
docker compose exec -T airflow-scheduler airflow dags unpause supabase_daily_to_gold

# Trigger riêng một ngày đã có finalized runs.
docker compose exec -T airflow-scheduler airflow dags trigger \
  --conf '{"business_date":"2026-11-05","reconcile_days":1}' \
  supabase_daily_to_gold
```

DAG đọc finalized runs và raw objects, không bật collector WAQI/Ninjas. Thiếu
WAQI/inventory sai có thể chặn publication; Ninjas dùng availability policy
riêng, không điền thiếu thành 0.

Ngừng lập lịch mới bằng các lệnh sau; pause không hủy task đang chạy:

```bash
docker compose exec -T airflow-scheduler airflow dags pause landing_batch_to_gold
docker compose exec -T airflow-scheduler airflow dags pause supabase_daily_to_gold
```

Theo dõi task/log trong Airflow UI. Khi lỗi, kiểm tra log và retry task trong
cùng DagRun; không tự xóa lease `aq_active_build`.

## 5. Chạy backend, frontend và chatbot

Historical cần Trino và publication đã activate. Live cần `LIVE_DATABASE_URL`,
`LIVE_SUPABASE_URL`, `LIVE_SUPABASE_SERVICE_KEY`, `LIVE_STORAGE_BUCKET`.
Auth backend cần `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`.

Tạo/sửa `frontend/.env.local` để đăng nhập và dùng Supabase Realtime:

```dotenv
VITE_SUPABASE_URL=https://PROJECT_REF.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=YOUR_BROWSER_SAFE_PUBLISHABLE_OR_ANON_KEY
```

Chỉ dùng publishable/anon key trong frontend. Với chatbot, thêm vào `.env`
backend rồi restart API:

```dotenv
GEMINI_API_KEY=YOUR_SERVER_KEY
GEMINI_MODEL=gemini-3.5-flash-lite
```

Model phải được tài khoản cấp quyền. Không đặt Gemini/service key trong `VITE_*`.

**Terminal 1 — API:**

```bash
backend/.venv/bin/python scripts/serve_api.py --host 127.0.0.1 --port 8000
```

Khi phát triển, có thể dùng `--reload`:

```bash
backend/.venv/bin/python scripts/serve_api.py --host 127.0.0.1 --port 8000 --reload
```

**Terminal 2 — frontend:**

```bash
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Nếu API ở cổng khác, thay lệnh frontend bằng:

```bash
API_PROXY_TARGET=http://127.0.0.1:8010 \
  npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

| Trang | URL |
| --- | --- |
| Dashboard | http://127.0.0.1:5173 |
| Login | http://127.0.0.1:5173/login |
| Expert | http://127.0.0.1:5173/expert |
| Admin | http://127.0.0.1:5173/admin |
| Swagger API | http://127.0.0.1:8000/docs |

Expert/Admin cần đúng role. Dừng API/Vite bằng `Ctrl+C` trong từng terminal.
Sau khi đổi env frontend, restart Vite; nếu dùng build thì build lại.

## 6. Kiểm tra API, schema và publication

```bash
curl -fsS http://127.0.0.1:8000/api/health
curl -fsS http://127.0.0.1:5173/api/health
curl -fsS 'http://127.0.0.1:8000/api/health/ready?mode=history'
curl -fsS 'http://127.0.0.1:8000/api/health/ready?mode=live'
curl -fsS 'http://127.0.0.1:8000/api/health/ready?mode=all'
curl -fsS http://127.0.0.1:8000/api/history/catalog

docker compose exec -T trino trino --execute 'SHOW TABLES FROM iceberg.aq_silver'
docker compose exec -T trino trino --execute 'SHOW TABLES FROM iceberg.aq_gold'

backend/.venv/bin/python scripts/lakehouse_ops.py verify
backend/.venv/bin/python scripts/verify_clean_rebuild.py \
  --compose docker-compose.yml --project air-quality-lakehouse \
  --output reports/rebuild-verification
```

Health trả `{"status":"ok"}` chỉ xác nhận liveness. Readiness/catalog kiểm tra
phụ thuộc tương ứng. Verification kiểm schema, pins, checksum; không thay thế
nghiệm thu đủ dữ liệu cho mọi nguồn/năm. `history_not_initialized` thường là
chưa có publication activate.

## 7. Kiểm thử và build

### 7.1. Backend và frontend

```bash
backend/.venv/bin/python -m pip install pytest
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests -q

# Chạy riêng chatbot khi cần.
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_chatbot.py -q

npm --prefix frontend test
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

Các lệnh này chạy test hiện có, không tự chứng minh tích hợp Supabase/Gemini
thật hoặc kiểm thử Spark toàn pipeline.

### 7.2. Xem bản build local

```bash
npm --prefix frontend run preview -- --host 127.0.0.1 --port 4173 --strictPort
```

Mở http://127.0.0.1:4173. Output build ở `frontend/dist/app/`; preview vẫn cần API.

### 7.3. Browser regression Expert

```bash
backend/.venv/bin/python -m pip install playwright
backend/.venv/bin/python -m playwright install chromium
```

Script hiện tìm Chromium headless shell dưới `~/.cache/ms-playwright/` và đọc
`frontend/.env.local`; cần file này có `VITE_SUPABASE_URL` hợp lệ. Chạy Vite
ở phần 5 rồi, trong terminal khác:

```bash
EXPERT_TEST_URL=http://127.0.0.1:5173 \
  backend/.venv/bin/python frontend/tests/expert_workspace_browser.py
```

Artifacts mặc định ở `/tmp/tlcn-expert-workspace`; có thể đổi bằng
`EXPERT_TEST_ARTIFACTS`. Test dùng API/auth fixtures, không phải nghiệm thu cloud.
Nếu chủ động chụp trạng thái baseline, dùng:

```bash
EXPERT_TEST_URL=http://127.0.0.1:5173 \
EXPERT_TEST_ARTIFACTS=/tmp/tlcn-expert-workspace-baseline \
  backend/.venv/bin/python frontend/tests/expert_workspace_browser.py --baseline
```

Baseline là chế độ riêng; không dùng nó thay cho lượt regression thông thường.

Các chế độ kiểm tra riêng của cùng script (chọn một khi cần):

```bash
EXPERT_TEST_URL=http://127.0.0.1:5173 \
  backend/.venv/bin/python frontend/tests/expert_workspace_browser.py --smoke
EXPERT_TEST_URL=http://127.0.0.1:5173 \
  backend/.venv/bin/python frontend/tests/expert_workspace_browser.py --states
EXPERT_TEST_URL=http://127.0.0.1:5173 \
  backend/.venv/bin/python frontend/tests/expert_workspace_browser.py --matrices
```

## 8. Migration Gold và rollback

Stack phải đang chạy, có publication hợp lệ và Spark mount đúng checkout.
Kiểm trước rồi mới áp dụng nếu cần:

```bash
backend/.venv/bin/python scripts/migrate_gold_layout.py --check
backend/.venv/bin/python scripts/migrate_gold_layout.py --apply
```

Migration phân vùng ba bảng metric Gold theo tháng/granularity, dùng writer
lock và xác minh nội dung/pins. Giữ publication ID trước migration để rollback.
Không cần restart service cho migration này.

```bash
backend/.venv/bin/python scripts/lakehouse_ops.py process -- --restore PRIOR_PUBLICATION_ID
```

Với Compose/project khác, truyền `--compose PATH --project NAME`; riêng
`lakehouse_ops.py process` đặt hai tùy chọn này **trước** dấu `--`.

## 9. Công cụ vận hành bổ sung

### 9.0. Chạy Spark qua CLI có writer lease

Ưu tiên DAG ở phần 4 cho pipeline thông thường. Nếu cần chạy CLI có giới hạn,
wrapper dưới đây lấy writer lease và gọi `lakehouse/run.py`; đây là lệnh ghi
dữ liệu và có thể công bố dữ liệu, không phải chế độ xem thử.

```bash
# CAMS một ngày, incremental (mặc định của run.py).
backend/.venv/bin/python scripts/lakehouse_ops.py process -- \
  --sources cams --start 2024-01-02 --end 2024-01-03 --mode incremental
```

Chỉ chạy khi nguồn/phụ thuộc địa lý đã sẵn sàng. Có thể dùng `--mode full`
khi chủ động cần xử lý full scope; không tự đổi chế độ để bỏ qua lỗi.
Các source tĩnh hỗ trợ gồm `geography`, `reference_admin`, `waqi`, `emissions`;
scope ngày không biến những source này thành nạp đúng một ngày.
Với `--sources providers`, phải có `--provider-root` đã xác minh dưới đường
dẫn container, vì repo không giữ raw API lịch sử để tự replay.

### 9.1. Stage provider thủ công

Daily DAG đã làm staging; chỉ dùng CLI khi cần kiểm tra riêng. Công cụ cần
`psycopg2` và đọc credential từ môi trường process, không tự đọc `.env`.
Để nạp `.env` qua python-dotenv mà không in credential:

```bash
backend/.venv/bin/python -m pip install psycopg2-binary 'python-dotenv[cli]'
backend/.venv/bin/dotenv -f .env run -- \
  backend/.venv/bin/python scripts/stage_providers.py \
  --source waqi --start 2026-11-05 --end 2026-11-06 \
  --destination data/supabase-sync/manual-waqi/provider-manifests
```

Đổi `--source api_ninjas` và dùng destination riêng nếu cần Ninjas. Destination
phải kết thúc bằng `provider-manifests`. Staging đọc cloud, ghi bản local,
không gọi collector hoặc ghi cloud.

### 9.2. Audit/sửa cấu hình Supabase Live

```bash
# Mặc định chỉ lập kế hoạch đọc.
PYTHONPATH=backend backend/.venv/bin/python scripts/repair_live_supabase.py

# Chỉ chạy sau khi xem kế hoạch và chọn áp dụng thay đổi cloud.
PYTHONPATH=backend backend/.venv/bin/python scripts/repair_live_supabase.py --apply

# Chỉ khi cần khôi phục cron credential bị thiếu.
PYTHONPATH=backend backend/.venv/bin/python scripts/repair_live_supabase.py \
  --apply --restore-cron-credential
```

Cần migration connection xác định đúng project; script lưu backup trước thay
đổi và không tự gọi collector.

### 9.3. Cleanroom riêng

```bash
backend/.venv/bin/python scripts/lakehouse_ops.py prepare-cleanroom \
  --output .local/cleanroom-command-check
```

Output phải chưa tồn tại. Lệnh tạo Compose tách biệt và bản staging local,
chưa khởi động stack. File Compose sinh ra chứa credential, không commit.
Để vận hành cleanroom, dùng đường dẫn Compose và project được lệnh in ra với
`--compose`/`--project` của `lakehouse_ops.py`.

### 9.4. Xem tùy chọn đầy đủ của CLI

```bash
backend/.venv/bin/python scripts/lakehouse_ops.py --help
backend/.venv/bin/python scripts/verify_landing_sources.py --help
backend/.venv/bin/python scripts/verify_clean_rebuild.py --help
backend/.venv/bin/python scripts/migrate_gold_layout.py --help
backend/.venv/bin/python scripts/preserve_bronze.py --help
backend/.venv/bin/python scripts/stage_providers.py --help
PYTHONPATH=backend backend/.venv/bin/python scripts/repair_live_supabase.py --help
```

## 10. Benchmark

Chỉ chạy khi cần đo hiệu năng: fixture builder ghi vào namespace riêng
`perf_dashboard_*` và có thể tốn nhiều thời gian/dung lượng. Không dùng kết quả
fixture để khẳng định hiệu năng production. Giữ checkpoint của các lần đo.

### 10.1. Dựng fixture và đo SQL/API

```bash
mkdir -p reports/dashboard-performance
backend/.venv/bin/python scripts/benchmark_dashboard.py \
  --schema perf_dashboard_reference --build \
  --checkpoints reports/dashboard-performance/source-pins.json

backend/.venv/bin/python scripts/benchmark_dashboard.py \
  --schema perf_dashboard_reference \
  --checkpoints reports/dashboard-performance/source-pins.json \
  --output reports/dashboard-performance/source-sql.json \
  --layout-output reports/dashboard-performance/calendar-layout.json
```

Dựng layout Spark: thay ba placeholder bằng snapshot 20 năm trong
`source-pins.json`, theo thứ tự pollutant, environmental, IAQI.

```bash
docker compose cp scripts/benchmark_dashboard_layout.py spark-master:/tmp/dashboard-layout.py
docker compose exec -T -e LAKEHOUSE_WRITER_LOCK_DIR= spark-master \
  /opt/spark/bin/spark-submit --master 'local[2]' --driver-memory 3g \
  /tmp/dashboard-layout.py --schema perf_dashboard_reference \
  --source-snapshots POLLUTANT_PIN ENVIRONMENTAL_PIN IAQI_PIN \
  > reports/dashboard-performance/layout-build.log 2>&1

backend/.venv/bin/python scripts/benchmark_dashboard.py \
  --schema perf_dashboard_reference \
  --checkpoints reports/dashboard-performance/source-pins.json \
  --grain-build-log reports/dashboard-performance/layout-build.log \
  --grain-checkpoints reports/dashboard-performance/grain-pins.json

PYTHONPATH=backend backend/.venv/bin/python scripts/benchmark_dashboard_api.py \
  --checkpoints reports/dashboard-performance/grain-pins.json \
  --output reports/dashboard-performance/grain-api.json --samples 20

PYTHONPATH=backend backend/.venv/bin/python scripts/benchmark_dashboard_api.py \
  --checkpoints reports/dashboard-performance/grain-pins.json \
  --output reports/dashboard-performance/grain-paired.json --samples 24 --paired-cold
```

Fixture builders hỗ trợ `--resume` khi tiếp tục đúng bộ checkpoint đã kiểm tra.
Lệnh Spark trên bỏ writer lock chỉ trong process benchmark có namespace riêng;
không dùng cấu hình này cho job Gold phục vụ ứng dụng.

### 10.2. Browser profiling

Build bản profiling và chạy fixture server (terminal riêng):

```bash
DASHBOARD_REACT_PROFILE=1 npm --prefix frontend run build
PYTHONPATH=backend backend/.venv/bin/python scripts/benchmark_dashboard_api.py \
  --checkpoints reports/dashboard-performance/grain-pins.json \
  --serve 8027 --frontend frontend/dist/app
```

Terminal khác, cần Playwright và Google Chrome ở đường dẫn `--chrome`:

```bash
backend/.venv/bin/python frontend/tests/dashboard_performance.py \
  --url http://127.0.0.1:8027 --fixture 20 --rounds 10 \
  --chrome /usr/bin/google-chrome \
  --output reports/dashboard-performance/browser-20y.json
```

Lặp với `--fixture 2`, `5`, `10` và output khác. Fixture server dùng auth giả
lập và chỉ bind loopback. Build lại bình thường khi kết thúc profiling.

## 11. Backup và reset local

Checkout mới không cần reset. Trước backup/reset, bảo đảm không có DAG/writer
đang chạy; không tự xóa lease hoặc nguồn/checkpoint. Lệnh dump PostgreSQL
dưới đây **không** backup toàn bộ MinIO/Nessie.

### 11.1. Kế hoạch reset, dump PostgreSQL và bảo toàn Bronze

```bash
mkdir -p reports/pre-reset
backend/.venv/bin/python scripts/lakehouse_reset_plan.py > reports/pre-reset-plan.json
docker compose exec -T postgres sh -c \
  'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
  > reports/pre-reset/postgres.sql

# Inventory Bronze, chưa copy dữ liệu.
backend/.venv/bin/python scripts/preserve_bronze.py

# Thay đường dẫn bằng nơi backup mới, đủ dung lượng và nằm ngoài volume bị xóa.
backend/.venv/bin/python scripts/preserve_bronze.py \
  --copy --destination /PATH/TO/NEW/bronze-backup
backend/.venv/bin/python scripts/preserve_bronze.py \
  --verify --destination /PATH/TO/NEW/bronze-backup
```

Giữ nguồn Landing, `.env`, contracts/references và `data/checkpoints/`.
Kiểm tra dữ liệu API còn có thể tái tạo; lịch sử raw đã mất không tự phục hồi
bằng reset. Backup Bronze không thay thế backup catalog/publication nếu cần
khôi phục nguyên trạng.

### 11.2. Xóa volume — chỉ khi đã quyết định reset

**Các lệnh sau xóa dữ liệu named volume PostgreSQL, MinIO, Nessie và lịch sử
Airflow. Chỉ chạy sau khi đã đọc kế hoạch reset và xác minh nguồn/backup.**

```bash
docker compose down -v
./scripts/lakehouse-bootstrap.sh
```

Sau reset, nạp lại dữ liệu bằng phần 4, xác minh publication bằng phần 6 rồi
mới chạy dashboard. Bootstrap riêng không phục hồi dữ liệu đã xóa.

## Tài liệu đối chiếu

- [Chạy từ đầu](RUN_FROM_SCRATCH.md), [Dashboard](RUN_DASHBOARD.md).
- [Pipeline và publication](PIPELINE.md), [Dữ liệu nguồn](DATA.md).
- [Chatbot](CHATBOT.md), [Script vận hành](../scripts/README.md).
- [Phương pháp và kết quả benchmark](PERFORMANCE_OPTIMIZATION.md).
