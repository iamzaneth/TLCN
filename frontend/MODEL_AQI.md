# AQI mô hình trên dashboard

Frontend đọc AQI đã materialize trong Gold qua FastAPI; browser không tự chuyển
đổi nồng độ hoặc tính AQI. Phương pháp CAMS hiện tại là
`cams-model-aqi-trapezoidal-v2`, profile `cams_model_six_pollutants_v2`, gồm
PM2.5, PM10, CO, NO₂, SO₂, O₃. Giao diện giữ nhãn model-estimated và caveat khí
ở model level 60; không trình bày như quan trắc trạm.

Lịch ở trang tỉnh mặc định chọn model khi source là CAMS, có tùy chọn VN_AQI
tham chiếu riêng. Phân bố AQI CAMS trên dashboard chọn cùng method v2. Tầng Gold
lưu tổng AQI ngày hợp lệ và số ngày hợp lệ. AQI của tháng hoặc năm bằng tổng
chia cho số ngày hợp lệ khi đủ điều kiện độ phủ. Không làm tròn trước khi tổng
hợp. Giá trị 0 hợp lệ và dữ liệu thiếu giữ NULL.
API `/api/dashboard` và `/api/admin/dashboard` nhận `resolution=monthly|yearly`.
Khoảng ngày lọc theo ngày bắt đầu của kỳ đã tổng hợp trong Gold. Độ phủ của kỳ
phản ánh các ngày có dữ liệu hợp lệ của kỳ đó. Chọn một tỉnh để xem chuỗi AQI
của tỉnh đó.

Calendar requests pin timeline, compatibility, series và method khi có. Request
có thể hủy; response của lựa chọn tỉnh/method trước không thay dữ liệu hiện tại.
Tooltip giữ ngày, source, method, origin, status và missing reason. Missing giữ
trống. Cả hai vai trò User/Admin dùng chung calendar/detail components.

Xem [luồng dữ liệu](../docs/PIPELINE.md),
[schema Gold](../docs/LAKEHOUSE_SCHEMA.md) và [chạy FE/BE](../docs/RUN_DASHBOARD.md).

Expert cũng nhận AQI qua `/api/expert/catalog` và `/api/expert/analysis`.
Chuỗi phân tích có grain tháng; Mean/Median/phân vị, trượt, mùa vụ và tương quan
dùng AQI tháng từ dashboard. `series[].annual` trả thống kê từng năm trên các
tháng thuộc khoảng chọn, gồm n/kỳ vọng, độ phủ và điều kiện sử dụng. Mean năm
của AQI cân theo số ngày hợp lệ của các tháng trong kỳ. Mean năm của biến vật
lý trong Expert giữ định nghĩa trung bình các giá trị tháng hợp lệ.
