# Dashboard chất lượng không khí

[Danh mục tài liệu](../README.md)

Dashboard React/TypeScript có hai vai trò User và Admin, dùng chung FastAPI.
API truy vấn các snapshot Gold đã công bố qua Trino. FE/BE cần đường kết nối
đến Lakehouse và publication hợp lệ để hiển thị dữ liệu.

```text
Silver → Spark Gold → Iceberg release/timeline → Trino → FastAPI → React
```

| Nội dung | Tài liệu |
| --- | --- |
| Live Supabase, cache và Realtime | [Live serving](live-monitoring.md) |
| Bản đồ Live, lớp nguồn và thời gian | [Live map](live-choropleth.md) |
| Kiểm thử, dịch vụ thật và output tạm | [Verification](live-verification.md) |
| Cài môi trường, chạy FE/BE, build và xử lý lỗi | [Chạy dashboard](run-dashboard.md) |
| Dữ liệu, endpoint và quy ước thời gian | [Luồng xử lý](data-processing.md) |
| Phát thải theo ngành và nguồn dành cho quản trị | [Khai thác phát thải](emissions.md) |
| Gold, source contracts và AQI | [Mô tả Gold](../lakehouse/GOLD.md) |
| Cấu trúc code frontend | [Frontend README](../../frontend/README.md) |
| Cấu hình và code backend | [Backend README](../../backend/README.md) |

Giao diện có bản đồ, nồng độ, xu hướng, phân tích chất lượng và lịch AQI 12 tháng
ở trang tỉnh. CAMS mặc định chọn AQI mô hình sáu chất v2; người dùng có thể chọn
VN_AQI tham chiếu ở lịch. Nồng độ và 14 chỉ số môi trường được trình bày theo
đơn vị trong metadata, tách biệt với chỉ số AQI.

Phạm vi hành chính gồm 34 tỉnh/thành. Hoàng Sa thuộc Đà Nẵng (`48`), Trường Sa
thuộc Khánh Hòa (`56`); bản đồ hiển thị riêng hình học quần đảo nhưng chọn theo
tỉnh chủ quản. API trao đổi UTC, giao diện hiển thị giờ Việt Nam. Dữ liệu thiếu
không được thay bằng 0.
