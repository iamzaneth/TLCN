# Bản đồ Live: điểm đại diện tỉnh và trạm WAQI

Tài liệu mô tả hiện trạng. Hướng dẫn chạy tại [Live serving](live-monitoring.md),
kiểm thử tại [verification](live-verification.md). Live và Historical dùng chung
phần trình bày địa lý; dữ liệu và truy vấn luôn độc lập.

## Hai lớp dữ liệu

- Polygon tỉnh dùng duy nhất API Ninjas operational `city_proxy` hợp lệ, đã xác
  minh, tọa độ khớp tỉnh và overall AQI hữu hạn, không âm. Nhãn:
  **API Ninjas · Điểm đại diện tỉnh**. Đây là AQI tại điểm thành phố đại diện,
  không phải trung bình hay quan trắc trên toàn tỉnh.
- WAQI là marker tại tọa độ trạm đã xác minh, nằm trên polygon và có AQI riêng.
  Chỉ trạm WAQI tham gia clustering. Cụm hiển thị số trạm, không tính AQI gộp.
- Không dùng WAQI, Gold, tỉnh lân cận, giá trị 0 hay nội suy để lấp polygon thiếu.
  Bản ghi invalid, mismatch, ambiguous hoặc out-of-coverage chỉ phục vụ chẩn đoán.

`provinceProxies` join bằng mã tỉnh chuẩn. Nếu nhiều proxy cùng hợp lệ, chọn
collection mới nhất, rồi source key theo thứ tự từ điển; không lấy trung bình.
Bộ lọc áp dụng cho các lớp hiển thị; mặc định mở cả hai nguồn.

Giữ nguyên GeoJSON 34 tỉnh và hai display geometry quần đảo. Hoàng Sa lấy mã cha
Đà Nẵng `48`, Trường Sa lấy mã cha Khánh Hòa `56`, không tạo thêm tỉnh.

## Nền bản đồ và màu

`WorldBasemap` dùng Natural Earth GeoJSON cục bộ, không tile, địa hình, ảnh vệ tinh,
nhãn đường hoặc POI. Attribution Natural Earth vẫn hiển thị. Historical dùng
palette đất/nước ban đầu; Live dùng nền trung tính. `ProvinceBoundaryLayer`
nhận style riêng cho Live, không thay phương pháp/màu Gold.

- API Ninjas: gradient số từ `#e0f2f1` tới `#552d82`, với
  `t = sqrt(clamp(AQI / 500, 0, 1))`. Miền màu 0–500 là lựa chọn hiển thị,
  không phải ngưỡng sức khỏe. Giá trị trên 500 giữ số thật và bão hòa màu.
  Tài liệu provider không xác lập ngưỡng tương thích với VN_AQI.
- WAQI: palette riêng, các mốc ≤50, ≤100, ≤150, ≤200, ≤300 và >300;
  không gắn nhãn là AQI Việt Nam tự tính.
- Không có proxy hợp lệ: `#e7ecea`. Dữ liệu cũ: viền đứt, tách biệt với màu AQI;
  vẫn giữ giá trị và thời gian thật.

`MapSizeSync` tính zoom tối thiểu theo kích thước panel và extent Việt Nam
`[[7,102],[23.6,118]]`. Tại mức tổng quan, map được đưa về Việt Nam;
không thể zoom out ra toàn thế giới. Zoom/pan sâu hơn và cả hai quần đảo vẫn hoạt
động. Resize/đổi mode không khởi tạo lại Leaflet hoặc xóa lựa chọn.

## Nhãn và thời gian

Tên API Ninjas hiển thị theo tên tỉnh chuẩn có dấu; thành phố đại diện tách riêng
và được chuẩn hóa qua `locationLabels`. Tên gốc, source key, query point và snapshot
không bị sửa. Search chấp nhận cả có dấu và không dấu; không đoán tên lạ.

`relativeTime` chỉ nhận UTC/offset rõ ràng. WAQI ưu tiên thời gian quan trắc đã xác
minh, giữ collection riêng. API Ninjas dùng collection, không tạo observation time.
Thời gian cache, HTTP hoặc Realtime không được dùng thay tuổi dữ liệu nguồn.

Các bucket đều làm tròn xuống: dưới một phút; 1–4 phút thực; 5–59 phút theo bậc
5 phút; dưới 24 giờ là giờ và phần dư 5 phút; dưới 7 ngày là ngày và giờ;
lâu hơn là số ngày. Timestamp thiếu có nhãn riêng; tương lai không được coi là
mới cập nhật. Exact time dùng UTC+7. Freshness, chất lượng và kết nối là các khái
niệm riêng. `useSourceClock` dùng chung một timer phút, không gọi API và không
remount map; reconcile khi tab trình duyệt hiện lại.

## Panel và hiệu năng hover

`MapHoverCard` là shell dùng chung cho Stream/Historical. Panel mở sát góc con trỏ,
clamp theo cửa sổ và chiều ngang bản đồ, tránh zoom controls; giữ yên khi con trỏ
hoặc focus vào nội dung để bấm chi tiết. Keyboard/touch vẫn có điểm neo phù hợp.

- DOM panel được dùng lại giữa các bản ghi hợp lệ. Observer/listener không bị dựng
  lại khi chỉ thay nội dung. Kích thước được cache; di chuyển dùng `translate3d`
  và một animation frame, không đọc layout ở từng pointer event.
- Boundary, callback và lớp trạm ổn định qua hover. Không ghi lại style tỉnh khác,
  tạo lại cluster icon hoặc làm mất focus marker chỉ vì mở panel.
- Stream mở sau 40ms, đóng hover sau grace 180ms; Historical có grace 160ms.
  Hover và pinned selection tách biệt. Escape, close, focus, tap và detail action
  được hỗ trợ; panel của mode bị ẩn không tràn sang mode còn lại.
- Hover dùng dữ liệu snapshot chung; không fetch detail/history. Source revision
  cập nhật polygon/marker/panel hiện tại, vẫn giữ zoom, pan và lựa chọn.

## Địa lý và vận hành

Declared canonical code được ưu tiên hơn alias tên; không bỏ qua phép kiểm tra
polygon, lỗ, tọa độ hoặc ambiguity. Thiếu AQI hợp lệ không bị đếm thành sai vị trí.
Độ phủ trạm, proxy, hợp lệ, fresh và kết hợp được tính riêng từ dữ liệu hiện tại.

Điểm đại diện và migration được quản lý bằng cấu hình versioned trong
`supabase/config/` và `supabase/migrations/`. Xem [bảo trì điểm đại diện](../supabase/README.md#bảo-trì-điểm-đại-diện-api-ninjas).
Chỉ tính độ phủ sau khi có collection hợp lệ ở điểm đã xác minh; không dùng kết
quả audit cũ để khẳng định hiện tại đủ 34/34 tỉnh. Manifest cũ giữ nguyên.

Live tiếp tục dùng validated cache, manifest/raw SHA-256, SSE/Realtime, conditional
GET/ETag và polling fallback. Gold timelines, calendars, analytics và data contracts
không sử dụng Live snapshot. Không có cache TTL một giờ ngăn cập nhật mới.
