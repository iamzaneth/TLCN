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

## Priority Areas và nguồn phát thải Admin

`GET /api/admin/priorities?year=2025` yêu cầu role admin và chọn năm độc lập
với Historical. Repository đọc `mart_air_quality_hourly` theo timeline/snapshot
đã công bố và 34 tỉnh trong `dim_location`; tổng hợp mẫu PM2.5 CAMS hợp lệ theo
cadence gốc 1 hoặc 3 giờ, năm lịch Việt Nam. Chỉ xếp hạng khi năm hoàn chỉnh,
100% mẫu kỳ vọng, không trùng/sai mốc và hợp đồng tương thích. Đây là chính sách
đầy đủ dữ liệu thận trọng của ứng dụng, không phải ngưỡng WHO. Mức WHO 2021 là
tham chiếu nồng độ, không phải kết luận sức khỏe hay tuân thủ. Endpoint trả cả
nhóm chưa đủ điều kiện, số mẫu, độ phủ, lý do và metadata publication.

Code và test fixture đã có; SQL và dữ liệu publication thực chưa được kiểm thử
với Trino trong môi trường phát triển trước đó. Cần xác minh trên hệ thống chạy
thật trước khi công bố kết quả. `/api/admin/dashboard` vẫn trả `priorityAreas`
rỗng; bảng dùng endpoint riêng.

`GET /api/admin/emissions/sources` tái sử dụng `ProvinceValidator` của Live để
xác minh polygon cho nguồn điểm có tọa độ hợp lệ từ 2026; trả trạng thái và phiên
bản ranh giới. Không gán tọa độ mới cho bản ghi lịch sử hoặc vùng tổng hợp.

Cài dependencies kiểm thử và chạy tests theo
[scripts README](../scripts/README.md). Chi tiết dữ liệu/API trong
[luồng dashboard](../docs/dashboard/data-processing.md) và
[Gold runbook](../lakehouse/gold/RUNBOOK.md).

Live Monitoring is a separate, read-only Supabase path under `/api/live/*`.
It starts independently of Trino; existing historical endpoints retain their Gold
channel. See [Live serving, migration, security and verification](../docs/dashboard/live-monitoring.md)
for server configuration, browser-safe Realtime keys and deployment instructions.
