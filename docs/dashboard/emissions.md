# Phát thải trong trang quản trị

Trang `/admin/emissions` khai thác Climate TRACE từ bản Gold đang công bố.
Điều hướng **Chất lượng không khí / Phát thải** nằm ở đầu trang quản trị.
Trang user không có điều hướng hoặc truy vấn danh sách nguồn phát thải.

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
chưa có đăng nhập/phân quyền chặn truy cập trực tiếp URL hoặc API quản trị.

Kiểm tra:

```bash
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_admin_emissions.py -q
npm --prefix frontend test
backend/.venv/bin/python scripts/verify_admin_emissions.py --base-url http://127.0.0.1:8027
node scripts/check_emissions_ui.mjs /path/to/playwright/index.mjs
```

Kiểm tra trình duyệt dùng `EMISSIONS_UI_URL` (mặc định `http://127.0.0.1:5187`),
cần frontend proxy đến API thật. Truy vấn phát thải dùng Gold thật; trang chất
lượng không khí dùng phản hồi lưu sẵn để kiểm tra điều hướng. Kết quả và ảnh
được ghi dưới `reports/emissions/`.
