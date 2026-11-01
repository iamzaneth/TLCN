# AQI mô hình trên dashboard

Frontend đọc AQI đã materialize trong Gold qua FastAPI; browser không tự chuyển
đổi nồng độ hoặc tính AQI. Phương pháp CAMS hiện tại là
`cams-model-aqi-trapezoidal-v2`, profile `cams_model_six_pollutants_v2`, gồm
PM2.5, PM10, CO, NO₂, SO₂, O₃. Giao diện giữ nhãn model-estimated và caveat khí
ở model level 60; không trình bày như quan trắc trạm.

Lịch ở trang tỉnh mặc định chọn model khi source là CAMS, có tùy chọn VN_AQI
tham chiếu riêng. Phân bố AQI CAMS trên dashboard chọn cùng method v2. Model
facts và reference concentration marts vẫn là các hợp đồng riêng. AQI tháng
không được tính bằng trung bình AQI ngày/giờ.

Calendar requests pin timeline, compatibility, series và method khi có. Request
có thể hủy; response của lựa chọn tỉnh/method trước không thay dữ liệu hiện tại.
Tooltip giữ ngày, source, method, origin, status và missing reason. Missing giữ
trống. Cả hai vai trò User/Admin dùng chung calendar/detail components.

Xem [luồng dữ liệu](../docs/dashboard/data-processing.md),
[Gold](../docs/lakehouse/GOLD.md) và [chạy FE/BE](../docs/dashboard/run-dashboard.md).
