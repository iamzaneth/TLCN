# Backend FastAPI

Historical dashboards use published Gold through Trino. Live dashboards independently
read Supabase operational data and verified private manifests. Missing Gold publication
or Trino returns 503 only for the historical path. Repository `.env` supplies server
defaults; process variables override it. Start with `scripts/serve_api.py` for bounded
shutdown of notification streams.

Cài và chạy từ repository root, khi Lakehouse đã sẵn:

```bash
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt

DASHBOARD_DATA_SOURCE=gold GOLD_SCHEMA=gold GOLD_CHANNEL=air_quality \
GOLD_TRINO_URI=http://127.0.0.1:8083 PYTHONPATH=backend \
backend/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --timeout-graceful-shutdown 5
```

Hướng dẫn đầy đủ, biến môi trường, proxy FE và xử lý lỗi:
[Chạy dashboard](../docs/dashboard/run-dashboard.md).
API docs tại [http://localhost:8000/docs](http://localhost:8000/docs).

| Thư mục | Vai trò |
| --- | --- |
| `app/api/` | Routes dashboard, Gold, health và dependencies |
| `app/core/config.py` | Cấu hình từ environment |
| `app/repositories/gold/` | Trino, snapshot/timeline, history, calendar và model AQI |
| `app/services/`, `app/schemas/` | Xử lý response và hợp đồng dữ liệu |
| `app/etl/`, `app/repositories/parquet/` | Công cụ nghiên cứu và test cô lập |
| `tests/` | Kiểm thử backend |

History pin timeline/snapshots và phân trang; daily/monthly projection dùng
`gold_serving_manifest` cho đúng timeline. Calendar có AQI reference/model v2;
model endpoint chỉ hỗ trợ `cams-model-aqi-trapezoidal-v2`. Environmental metrics
đọc cùng release/thời điểm, không ghép table heads vào publication cũ.

Cài dependencies kiểm thử và chạy tests theo
[scripts README](../scripts/README.md). Chi tiết dữ liệu/API trong
[luồng dashboard](../docs/dashboard/data-processing.md) và
[Gold runbook](../lakehouse/gold/RUNBOOK.md).

Live Monitoring is a separate, read-only Supabase path under `/api/live/*`.
It starts independently of Trino; existing historical endpoints retain their Gold
channel. See [Live serving, migration, security and verification](../docs/dashboard/live-monitoring.md)
for server configuration, browser-safe Realtime keys and deployment instructions.
