# Phát thải trong trang quản trị

Trang `/admin/emissions` khai thác Climate TRACE từ bản Gold đang công bố.
Điều hướng **Chất lượng không khí / Phát thải** nằm ở đầu trang quản trị.
Public Live có panel khám phá phát thải theo tỉnh/gần trạm qua API chỉ đọc riêng;
không dùng endpoint Admin.

- **Tổng quan và ngành**: chọn CO₂, PM2.5 hoặc SO₂, kỳ tháng/năm và năm.
  Tổng quốc gia, ngành và phân ngành dùng các cấp tổng hợp riêng, không cộng
  chồng. Chọn ngành để xem phân ngành không thay đổi tổng quốc gia.
- **Nguồn phát thải**: chọn riêng nguồn tại địa điểm cụ thể hoặc vùng tổng hợp,
  lọc theo ngành/năm, tìm mã nguồn, phân trang, xuất CSV của trang hiện tại.

Đơn vị trong dữ liệu hiện chưa được xác minh. Giao diện dùng “Giá trị theo nguồn”,
không tự gán tấn hoặc CO₂ tương đương. Không dùng lượng phát thải để tính AQI.
Vùng tổng hợp chưa đối chiếu với 34 tỉnh, không coi tọa độ đại diện là vị trí
nhà máy. Tổng danh sách nguồn không thay tổng quốc gia.

Kỳ năm gốc hiện có 2015–2020, kỳ tháng có 2021–tháng 6/2026. Kỳ thiếu không được
điền 0. So sánh năm trước chỉ dùng cùng các tháng có dữ liệu; nếu thiếu kỳ đối
chiếu, giá trị trước bằng 0 hoặc dữ liệu chưa đủ kỳ thì không tính tỷ lệ.

Các endpoint `/api/admin/emissions/catalog`, `/overview`, `/sources` đọc channel
`native_sources`, pin cùng `release_id` từ catalog. Không thay đổi pipeline hoặc
công bố lại Gold. User/admin hiện là phân luồng giao diện và endpoint; ứng dụng
đã có Supabase Auth và bảo vệ endpoint quản trị bằng role.

## Public spatial exploration

- Public chỉ truy vấn nguồn điểm có tọa độ theo từng observation phát thải từ
  2026; backend kiểm tra tọa độ và polygon tỉnh. Không dùng vị trí của bản ghi
  mới để gắn vào phát thải lịch sử thiếu tọa độ.
- Silver `emission_source_observation` lưu latitude/longitude theo từng source ×
  year × pollutant. Khi tọa độ thiếu, giá trị phát thải vẫn được giữ; spatial API
  loại bản ghi khỏi marker/khoảng cách và báo số thiếu vị trí ở phạm vi toàn quốc.
- Gold chưa có tên cơ sở/địa chỉ đã xác minh hay `admin_code`; UI dùng source ID
  và chỉ xác định tỉnh bằng point-in-polygon. Khoảng cách chỉ mô tả vị trí địa lý,
  không chứng minh hoạt động hiện tại hay quan hệ nhân quả với AQI.
- Đơn vị chưa xác minh bị ẩn cùng giá trị. Phát thải là dữ liệu kiểm kê theo kỳ,
  không phải dữ liệu Live.

Các giới hạn trên là tài liệu kỹ thuật cho bảo trì và diễn giải dữ liệu. Public UI
không hiển thị ghi chú về scope lọc, polygon, tọa độ thiếu hay quan hệ nhân quả;
nó chỉ trình bày các nguồn tìm thấy, khoảng cách, đơn vị có sẵn và trạng thái dữ
liệu phù hợp với người dùng.

Kiểm tra:

```bash
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_admin_emissions.py -q
npm --prefix frontend test
backend/.venv/bin/python scripts/verify_admin_emissions.py --base-url http://127.0.0.1:8027
```

Các kiểm thử tính tổng/phân trang/đơn vị nằm trong backend và frontend tests.
Kiểm chứng API ở trên dùng Gold hiện tại theo catalog, không dùng số liệu pilot
lưu sẵn. Thao tác kiểm tra UI thủ công: chuyển pollutant/kỳ/ngành, đổi loại nguồn,
phân trang/CSV, tìm kiếm, empty/error/retry, và kiểm tra mobile không tràn ngang.
