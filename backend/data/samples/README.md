# Dữ liệu Parquet nghiên cứu và kiểm thử

`cams/eac4_provinces/` chứa generation Parquet dùng bởi ETL/repository nghiên
cứu và các test cô lập. Dashboard runtime hiện chỉ đọc Gold qua Trino; `CURRENT`
ở đây không điều khiển publication của API đang chạy.

| Thành phần | Ý nghĩa |
| --- | --- |
| `CURRENT` | ID generation dùng bởi Parquet reader nghiên cứu |
| `runs/<id>/manifest.json` | Source/hash, units, phương pháp và scope |
| `runs/<id>/observations/` | Giá trị giờ và QC/coverage |
| `runs/<id>/monthly/` | Thống kê tháng và số mẫu |
| `runs/<id>/weights/` | Trọng số grid–region |

Các file lớn được tạo cục bộ, không đi kèm clone. Code ETL ở `backend/app/etl/`.
Luồng runtime xem [dashboard](../../../docs/dashboard/data-processing.md);
lệnh mở web xem [chạy FE/BE](../../../docs/dashboard/run-dashboard.md).
