# Công cụ chạy và kiểm tra dự án

Các lệnh chạy từ repository root. Lệnh pipeline trong
[RUN.md](../docs/operations/RUN.md); lệnh FE/BE trong
[dashboard run guide](../docs/dashboard/run-dashboard.md).

## Cài môi trường kiểm thử

Dùng Python 3.12 và Node.js 24. Nếu đã có virtualenv/backend dependencies,
chỉ cài thêm phần còn thiếu:

```bash
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-etl.txt pytest httpx
npm --prefix frontend ci
```

`requirements-etl.txt` bao gồm runtime requirements và các thư viện số học/GIS/
ecCodes cho ETL tests. Mở dashboard Gold thông thường chỉ cần
`backend/requirements.txt`.

## Kiểm tra code

```bash
backend/.venv/bin/python -m unittest discover -s scripts/tests -v
backend/.venv/bin/python -m unittest discover -s spark/jobs/bronze/tests -v
backend/.venv/bin/python -m unittest discover -s spark/jobs/silver/tests -v
PYTHONPATH=spark/jobs/gold backend/.venv/bin/python -m unittest discover -s spark/jobs/gold/tests -v
PYTHONPATH=airflow/dags backend/.venv/bin/python -m unittest discover -s airflow/tests -v
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests -q
npm --prefix frontend test
npm --prefix frontend run lint
npm --prefix frontend run build
```

`pytest.ini` giới hạn discovery mặc định vào backend; chạy pytest từ root không
tự import các scenario integration có thao tác ghi trong `scripts/`. Các suite
Bronze/Silver/Gold/Airflow ở trên vẫn được chạy riêng bằng unittest.

Các test GRIB thật có thể skip nếu thiếu nguồn cục bộ. Unit tests không chứng
minh Spark/Iceberg/Trino hay dữ liệu production đã được kiểm chứng.

## Runner và inventory

| Script | Chức năng |
| --- | --- |
| `run_gold.py` | Chia scope Gold thành chunks và submit Spark trong Compose |
| `run_medallion.py` | Inventory/checkpoint và chạy Landing → Bronze → Silver, tùy chọn Gold |
| `inventory_landing.py` | Kiểm kê đệ quy, file hashes và registry biến nguồn |
| `inventory_hourly_grib.py` | Kiểm tra GRIB của pipeline Parquet nghiên cứu |
| `audit_medallion_grib.py`, `verify_medallion_gold.py` | Đối chiếu GRIB/Gold theo scope cấu hình |
| `review_gold_sources.py` | Rà soát nguồn theo các kết nối và output cấu hình trong script |
| `health-check.ps1`, `test-spark.ps1`, `test-trino.ps1` | Helper PowerShell; xem Bash equivalents trong RUN |

Xem tham số trước khi chạy:

```bash
python3 scripts/run_gold.py --help
backend/.venv/bin/python scripts/run_medallion.py --help
backend/.venv/bin/python scripts/inventory_landing.py --help
```

Các helper PowerShell không tự nạp `.env` vào environment shell;
`health-check.ps1` cần các biến cổng tương ứng. Các ví dụ trong docs dùng Bash.

## Audit Gold hiện tại

Sau khi có Trino/publication:

```bash
PYTHONPATH=backend backend/.venv/bin/python scripts/audit_gold_modernization.py \
  --schemas gold --uri http://127.0.0.1:8083 \
  --output reports/gold/current-audit.json
```

Đây là read-only với Lakehouse, ghi evidence local và ghi lỗi riêng theo query.
Đọc output để biết query nào thành công, không chỉ dựa vào exit code.
Chọn schema/URI bằng tham số, không dùng số đếm hoặc namespace của pilot cũ
làm điều kiện sức khỏe cho deployment hiện tại.

## Regression tích hợp

Các script sau tạo/sửa dữ liệu trong namespace test, cần Docker stack và một
writer tại một thời điểm. Đọc docstring/cấu hình trước khi chạy:

| Script | Phạm vi |
| --- | --- |
| `test_gold_pipeline.py` | Spark → Iceberg → Trino, fixture và publication |
| `test_gold_history.py` | Timeline, correction/deletion, pagination và rollback |
| `test_gold_operations.py` | Operations trên fixture đã chuẩn bị |
| `test_gold_metric_withdrawal.py` | Withdraw toàn metric và kiểm tra validation |
| `test_gold_timeline_recovery.py` | Failure/retry của timeline publication |
| `benchmark_gold_timeline.py`, `gold_performance_checks.py` | Timeline/performance theo fixture của script |

Ví dụ chạy fixture pipeline và history riêng:

```bash
backend/.venv/bin/python scripts/test_gold_pipeline.py
GOLD_HISTORY_TEST_SCHEMA="gold_test_history_$(date -u +%Y%m%dT%H%M%SZ)" \
backend/.venv/bin/python scripts/test_gold_history.py
```

Giữ namespace mới cho lượt history khi cần bảo toàn evidence immutable.
Các scenario integration phụ thuộc fixture test đã chuẩn bị; không chạy chúng
với schema production. `gold_test_support.py` là runner dùng chung, không tự
chạy scenario hoặc publish dữ liệu khi được import.

## Kiểm tra trình duyệt

Dùng bộ Playwright hiện hành trong frontend thay cho các script nghiệm thu gắn
cứng theo năm/pilot. Unit/E2E không cần DB thật; suite operational dùng các server
được chọn qua `TLCN_OPERATIONAL_URL`. Xem [verification](../docs/dashboard/live-verification.md).
Kiểm chứng phát thải API với dữ liệu Gold hiện tại dùng
`verify_admin_emissions.py --base-url URL`.

## Live serving and operational repair

`serve_api.py --port 8011` starts the configured API with bounded graceful shutdown.
`repair_live_supabase.py` defaults to a read-only plan; explicit `--apply` saves a
private backup and applies reviewed additive infrastructure fixes without invoking
providers. `live_cloud_integration.py` creates/removes guarded test schemas and
publishes copies of existing real observations for an actual WAL/browser test.
See [Live serving](../docs/dashboard/live-monitoring.md) and
[verification and artifact retention](../docs/dashboard/live-verification.md).

`benchmark_live_cache.py` measures the validated Live cache with actual configured
PostgreSQL/Storage reads, warm hits, revision checks, local error injection and
sanitized restart persistence. It issues no collector/provider calls; results stay
in the latest ignored `reports/live/cache-benchmark.json` by default. Run with `PYTHONPATH=backend`
and the backend virtualenv. See `docs/dashboard/live-monitoring.md` for defaults.

## Test và output tạm

Bộ hồi quy trình duyệt chính: `npm --prefix frontend run test:e2e`. Kiểm chứng
dịch vụ thật: `TLCN_OPERATIONAL_URL=... npm --prefix frontend run test:operational`.
Xem [verification](../docs/dashboard/live-verification.md) để phân biệt fixture,
cloud test cô lập và dữ liệu thật. Mặc định chỉ giữ artifact khi lỗi; không thêm
báo cáo theo từng run vào docs. `TLCN_CAPTURE_ARTIFACTS=1` bật capture khi cần
review, và `npm --prefix frontend run test:clean` dọn output sau khi xem.

`audit_live_geography.py --api URL` là audit chỉ đọc; mặc định ghi đè
`reports/live/geography.json`. Các script migration/repair, manifest, checkpoint,
backup và receipt không thuộc phạm vi lệnh dọn artifact.
