# Chạy dashboard Gold-only

Backend mặc định chỉ tạo `GoldDashboardRepository`. `DASHBOARD_DATA_SOURCE=parquet`
bị từ chối; Parquet readers/ETL vẫn được giữ cho nghiên cứu và test cô lập.
Không có fallback khi thiếu publication hoặc Trino lỗi: API trả 503, UI có retry.

```bash
# Tại repository root; Trino và lakehouse phải chạy sẵn.
GOLD_TRINO_URI=http://127.0.0.1:8083 GOLD_SCHEMA=gold GOLD_CHANNEL=air_quality \
  PYTHONPATH=backend backend/.venv/bin/python -m uvicorn app.main:app --port 8000
# Terminal khác
npm --prefix frontend run dev
```

Vite dev và preview proxy `/api` đến `http://127.0.0.1:8000`; dùng
`API_PROXY_TARGET` để đổi địa chỉ. Không cần `VITE_DASHBOARD_SOURCE`; frontend
luôn dùng Gold. `docker-compose.yml` hiện phục vụ lakehouse, không đóng gói
FastAPI/frontend. Nếu chạy API trong container, đặt `GOLD_TRINO_URI` tới địa chỉ
Trino trong Docker network (không dùng loopback của container).

Mở `/user`, `/admin`, `/user/province/01`, `/admin/province/01`.
Các deep-link tỉnh giữ source/compatibility/timeline qua query string.
Production hosting phải rewrite các route này về `index.html` và proxy `/api`.

Gold cần cả `gold_current_release` và `gold_timeline_current` hợp lệ.
Không đổi schema sang `gold_test_*` hoặc publish fixture để làm dashboard có số.
Kiểm tra pointer, manifest và provenance trước khi sử dụng. Không chạy archive
backfill chỉ để mở UI. Quy trình publication/withdrawal nằm trong
[lakehouse runbook](../../lakehouse/gold/RUNBOOK.md).

Dashboard CAMS đọc AQI dự đoán đã materialize từ `fact_model_aqi_hourly` /
`fact_model_aqi_daily`, ghép đúng release, series và mốc thời gian trong timeline.
Lịch AQI mặc định chọn mô hình 6 chất; phân bố AQI ngày trên dashboard cũng dùng
`method_version=cams-model-aqi-trapezoidal-v2`. AQI tháng vẫn không định nghĩa.
AQI NULL khi mô hình thiếu dữ liệu vẫn cho phép xem concentration. CAMS instantaneous không đủ điều kiện
VN_AQI; missing không được thay bằng 0. CO hiển thị đúng unit response Gold.
14 environmental metrics đọc cùng release/time qua API riêng; column mass,
weather, PM1 không được đưa vào VN_AQI. Native provider indices và emissions
không được ghép vào concentration timeline.

API mới:

- `GET /api/gold/provinces/{code}/aqi-calendar?months=12&timeline_id=...&compatibility_id=...`
  trả `start`, `end` exclusive, timezone, valid_days và một row/ngày local.
  `end` tùy chọn là ngày neo tháng; mặc định theo cuối timeline nguồn, không theo
  đồng hồ hệ thống. Có `source`, `series_id`, `method_version`, `applicability_profile`.
- `GET /api/gold/environmental?admin_code=01&release_id=...&at=...`
  trả các metric có trong manifest, unit/physical_quantity/vertical support/QC.
  Không có table trong manifest → 503; thời điểm ngoài release → 422.

Dashboard compatibility giữ quy ước start/end inclusive cho filter UI cũ;
Gold history và calendar dùng start inclusive/end exclusive. Không đổi lẫn hai
quy ước. Calendar đọc daily AQI đã tính trong Gold, chỉ chọn pollutant carrier
`pm25` để không đếm lặp overall AQI trên sáu pollutant rows. Nhiều series trong
một tỉnh/ngày trả 422 và yêu cầu chọn series.

```bash
npm --prefix frontend test
npm --prefix frontend run lint
npm --prefix frontend run build
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests -q
```

Bằng chứng triển khai: [báo cáo Gold-only](../../reports/dashboard/gold-only/REPORT.md).

## Timeout khi xem lịch sử

Read path mới gom sáu pollutants, project ít cột và đọc tối đa ba nhóm snapshot song song.
Khi cập nhật code phải restart API nếu không dùng `--reload`; frontend production cần build lại.
Xem [kết quả sửa timeout](../../reports/dashboard/gold-only/HISTORY-TIMEOUT-FIX.md).
