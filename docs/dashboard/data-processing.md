# Luồng xử lý và hợp đồng dữ liệu dashboard

[Dashboard](README.md) · [Chạy FE/BE](run-dashboard.md)

## Luồng runtime

1. Spark Silver kiểm tra batch Bronze, chuẩn hóa đơn vị, QC và lineage.
2. Spark Gold tổng hợp theo vùng, tạo concentration facts, AQI và environmental
   marts, kiểm tra chất lượng rồi công bố release/timeline.
3. FastAPI resolve publication và truy vấn snapshot đã pin bằng Trino.
4. React nhận JSON, hiển thị bản đồ, bộ lọc, lịch, biểu đồ và bảng.

API không đọc GRIB và frontend không tính lại AQI hoặc nội suy dữ liệu thiếu.
Một lần công bố mới không thay snapshot của request/cursor đã pin timeline.
Xem [Gold](../lakehouse/GOLD.md) và [schema](../../lakehouse/gold/SCHEMA.md).

## Dữ liệu và AQI

- Nồng độ: PM2.5, PM10, CO, NO₂, SO₂, O₃; đọc unit từ metadata response.
- CAMS có thêm 14 biến môi trường: PM1, khí tổng cột, AOD và khí tượng. Trang
  tỉnh đọc chúng cùng `release_id` và thời điểm để giữ nhất quán với snapshot.
- AQI mô hình dùng `cams-model-aqi-trapezoidal-v2` và profile
  `cams_model_six_pollutants_v2`. Nồng độ instantaneous được suy ra interval mean
  bằng phương pháp hình thang trước khi tính. Khí vẫn ở model level 60.
- VN_AQI tham chiếu có method riêng `vn-aqi-1459-2019-project-v1`; CAMS
  instantaneous không đủ điều kiện quan trắc trạm, nên kết quả tham chiếu NULL.
- Provider AQI của WAQI/API Ninjas giữ origin/scheme và channel riêng; phát thải
  Climate TRACE giữ grain native. Không dùng chúng thay nồng độ CAMS.
- Không có AQI tháng bằng trung bình AQI giờ/ngày. Missing giữ NULL kèm reason.

## Endpoint

| Endpoint | Chức năng |
| --- | --- |
| `GET /api/health` | Kiểm tra tiến trình API |
| `GET /api/dashboard` | User dashboard |
| `GET /api/admin/dashboard` | Admin dashboard |
| `GET /api/dashboard/analytics` | Phân tích nồng độ theo kỳ |
| `GET /api/gold/history/catalog` | Timeline và các series/lane đã công bố |
| `GET /api/gold/history` | Lịch sử phân trang hourly/daily/monthly |
| `GET /api/gold/history/quality` | Coverage và thiếu dữ liệu theo publication |
| `GET /api/gold/history/aqi-distribution` | Phân bố AQI ở grain series/ngày |
| `GET /api/gold/model-aqi` | AQI mô hình hourly/daily |
| `GET /api/gold/provinces/{code}/aqi-calendar` | Lịch AQI ngày, tối đa 12 tháng |
| `GET /api/gold/environmental` | Chỉ số môi trường tại tỉnh/release/thời điểm |
| `GET /api/gold/native/emissions` | Phát thải native theo kỳ |
| `GET /docs` | OpenAPI và toàn bộ query parameters |

Ví dụ kiểm tra sau khi có Gold publication:

```bash
curl -fsS http://127.0.0.1:8000/api/gold/history/catalog
curl -fsS 'http://127.0.0.1:8000/api/dashboard?resolution=monthly'
curl -fsS 'http://127.0.0.1:8000/api/gold/provinces/01/aqi-calendar?months=12&source=cams&method_version=cams-model-aqi-trapezoidal-v2'
```

## Thời gian và truy vấn

Timestamp có offset và trao đổi bằng UTC; UI hiển thị UTC+7. Gold daily/monthly
và lịch AQI theo `Asia/Ho_Chi_Minh`. Bộ lọc dashboard compatibility dùng end
inclusive; Gold history/model/calendar dùng end exclusive. Daily/monthly history
cần bounds ở nửa đêm Việt Nam, ví dụ `2026-01-01T00:00:00+07:00`.

Truy vấn hourly giới hạn tối đa 31 ngày, daily tối đa 366 ngày theo từng API;
backend còn áp dụng row/snapshot budgets. Dùng monthly hoặc pagination cho
lịch sử dài. Khi dùng `cursor`, giữ nguyên filters; `timeline_id` và
`compatibility_id` giúp tái lập đúng scope. Query sai trả 422, thiếu publication
hoặc lỗi nguồn trả 503.

Calendar mặc định neo theo cuối timeline nguồn. AQI overall lặp trên long-grain
pollutant marts phải được đếm một lần mỗi series/ngày/phương pháp. Trung bình
nồng độ qua nhiều kỳ dùng sum/count, không trung bình các giá trị trung bình ngày.

## Code và dữ liệu nghiên cứu

`backend/app/etl/`, `backend/app/repositories/parquet/` và
`backend/data/samples/` phục vụ kiểm thử/nghiên cứu độc lập. `CURRENT` trong các
generation Parquet không điều khiển dashboard Gold. `DASHBOARD_PARQUET_PATH`
không chuyển runtime sang Parquet; factory chỉ chấp nhận nguồn `gold`.

Lệnh phát triển và kiểm tra nằm trong [scripts/README.md](../../scripts/README.md).
