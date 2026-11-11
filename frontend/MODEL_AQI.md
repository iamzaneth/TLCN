# AQI mô hình trên dashboard

Frontend đọc AQI đã materialize trong Gold qua FastAPI; browser không tự chuyển
đổi nồng độ hoặc tính AQI. Phương pháp CAMS hiện tại là
`cams-model-aqi-trapezoidal-v2`, profile `cams_model_six_pollutants_v2`, gồm
PM2.5, PM10, CO, NO₂, SO₂, O₃. Giao diện giữ nhãn model-estimated và caveat khí
ở model level 60; không trình bày như quan trắc trạm.

Lịch ở trang tỉnh mặc định chọn model khi source là CAMS, có tùy chọn VN_AQI
tham chiếu riêng. Phân bố AQI CAMS trên dashboard chọn cùng method v2. Model
facts và reference concentration marts vẫn là các hợp đồng riêng. Tầng dashboard tính AQI tháng bằng trung bình AQI ngày hợp lệ; AQI năm bằng
trung bình các AQI tháng hợp lệ (mỗi tháng trọng số bằng nhau). Không làm tròn
trước khi tổng hợp; giá trị 0 hợp lệ, thiếu giữ NULL và không thay bằng 0.
Đây là thống kê dashboard, chưa thay đổi hợp đồng hay materialize vào Gold.
API `/api/dashboard` và `/api/admin/dashboard` nhận `resolution=monthly|yearly`.
Khoảng ngày giới hạn các mẫu được sử dụng; kỳ chưa đầy đủ chỉ phản ánh phần
dữ liệu có trong khoảng chọn. Chọn một tỉnh để xem chuỗi AQI của tỉnh đó.

Calendar requests pin timeline, compatibility, series và method khi có. Request
có thể hủy; response của lựa chọn tỉnh/method trước không thay dữ liệu hiện tại.
Tooltip giữ ngày, source, method, origin, status và missing reason. Missing giữ
trống. Cả hai vai trò User/Admin dùng chung calendar/detail components.

Xem [luồng dữ liệu](../docs/architecture/GOLD_SCHEMA.md),
[Gold](../docs/architecture/GOLD_SCHEMA.md) và [chạy FE/BE](../docs/RUN_FROM_SCRATCH.md).

Expert cũng nhận AQI qua `/api/expert/catalog` và `/api/expert/analysis`.
Chuỗi phân tích có grain tháng; Mean/Median/phân vị, trượt, mùa vụ và tương quan
dùng AQI tháng từ dashboard. `series[].annual` trả thống kê từng năm trên các
tháng thuộc khoảng chọn, gồm n/kỳ vọng, độ phủ và điều kiện sử dụng. Mean năm
lấy trung bình các tháng hợp lệ, không cân trọng số theo số ngày.
