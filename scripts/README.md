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
backend/.venv/bin/python -m unittest discover -s spark/jobs/silver/tests -v
PYTHONPATH=spark/jobs/gold backend/.venv/bin/python -m unittest discover -s spark/jobs/gold/tests -v
PYTHONPATH=airflow/dags backend/.venv/bin/python -m unittest discover -s airflow/tests -v
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests -q
npm --prefix frontend test
npm --prefix frontend run lint
npm --prefix frontend run build
```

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
`audit_gold.py`, `diagnose_gold_aqi_null.py`, `verify_gold_serving.py`,
`verify_gold_readiness.py`, `verify_gold_dashboard_api.py` có scope/namespace
hoặc kỳ dữ liệu cố định trong code; không phải tất cả là health check chung
cho mọi deployment.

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
| `one_day_gold_*.py`, `verify_six_pollutant_aqi.py`, `check_six_pollutant_api.py` | Pilot model AQI một ngày với namespace/kỳ cố định |

Ví dụ chạy fixture pipeline và history riêng:

```bash
backend/.venv/bin/python scripts/test_gold_pipeline.py
GOLD_HISTORY_TEST_SCHEMA="gold_test_history_$(date -u +%Y%m%dT%H%M%SZ)" \
backend/.venv/bin/python scripts/test_gold_history.py
```

Giữ namespace mới cho lượt history khi cần bảo toàn evidence immutable.
Các test operations/readiness có thể phụ thuộc namespace fixture cụ thể, không
tự đổi theo biến của một script khác. Pilot không phải lệnh backfill production.

## Kiểm tra trình duyệt

`check_gold_ui.mjs` và `check_gold_history_ui.mjs` cần Playwright và Chrome.
Playwright không nằm trong dependencies frontend. `check_gold_ui.mjs` mặc định
đọc saved API responses, `--live` mới gọi server tại port 5178. History script
mặc định cũng port 5178 (đổi bằng `GOLD_UI_BASE_URL`) và yêu cầu fixture lịch sử
đúng các ngày/số row trong code; không dùng như smoke chung cho production.

`verify_hourly_dashboard.py` / `check_hourly_dashboard.mjs` kiểm tra đường
Parquet nghiên cứu trước đây, không phải luồng dashboard Gold hiện hành.
