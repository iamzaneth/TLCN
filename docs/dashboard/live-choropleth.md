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
  Marker có dạng biển báo với trụ trắng bo tròn; chân trụ neo đúng tọa độ trạm,
  phần biển giữ màu và số AQI. Chỉ trạm WAQI tham gia clustering. Cụm hiển thị
  số trạm, không tính AQI gộp.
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

- API Ninjas và WAQI dùng chung palette số trong `aqiColors`: ≤50 xanh
  `#009966`, >50–100 vàng `#ffde33`, >100–150 cam `#ff9933`, >150–200 đỏ
  `#cc0033`, >200–300 tím `#660099`, >300 đỏ nâu `#7e0023`.
  Các mốc lấy từ [thang màu WAQI](https://aqicn.org/scale/), dùng làm quy ước
  hiển thị chung theo yêu cầu sản phẩm. [API Ninjas](https://api-ninjas.com/api/airquality)
  công bố `overall_aqi` nhưng không xác lập phương pháp/ngưỡng phân loại tương ứng.
  Màu chung không khẳng định phương pháp hay phân loại sức khỏe của hai nguồn
  tương đương. Không tính lại AQI, không đổi scheme và không gắn nhãn VN_AQI.
  Polygon, marker, thẻ và chú giải đọc cùng palette; số liệu vẫn theo từng nguồn.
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

`MapHoverCard` là shell dùng chung cho Stream/Historical. Panel neo một góc ngang
hoặc dọc với con trỏ, chừa khoảng cách để không che con trỏ; tự đổi hướng theo
diện tích trống và tránh zoom controls. Khi vào nội dung, panel giữ yên để đọc.
Thẻ hover trên bản đồ Live có liên kết “Xem lịch sử” ở cuối nội dung: trạm WAQI
mở trang lịch sử trạm, còn tỉnh mở trang chi tiết tỉnh với nguồn CAMS. Liên kết
nằm ngay trong thẻ hiện có; rê chuột vào thẻ và nhấn liên kết không làm thẻ biến
mất. Bấm trạm hoặc tỉnh vẫn giữ hành vi chọn hiện tại. Keyboard/touch vẫn có điểm
neo phù hợp.

Public-facing explanatory text is limited to reading the displayed source and
AQI values. Coordinate checks, province-polygon matching, filtering bounds and
other implementation constraints remain in this guide rather than in the
hover card or map popup.

- DOM panel được dùng lại giữa các bản ghi hợp lệ. Observer/listener không bị dựng
  lại khi chỉ thay nội dung. Kích thước được cache; di chuyển dùng `translate3d`
  và một animation frame, không đọc layout ở từng pointer event.
- Boundary, callback và lớp trạm ổn định qua hover. Không ghi lại style tỉnh khác,
  tạo lại cluster icon hoặc làm mất focus marker chỉ vì mở panel.
- Stream mở sau 40ms, đóng hover sau grace 180ms; Historical có grace 160ms.
  Hover và pinned selection tách biệt. Rê chuột hoặc focus vào nội dung giữ thẻ
  mở để tương tác với liên kết lịch sử. Escape, close, focus, tap và detail action
  được hỗ trợ; panel của mode bị ẩn không tràn sang mode còn lại.
- Hover dùng dữ liệu snapshot chung; không fetch detail/history. Source revision
  cập nhật polygon/marker/panel hiện tại, vẫn giữ zoom, pan và lựa chọn.

## Toàn màn hình Stream

Nút “Toàn màn hình” mở bản đồ phủ cửa sổ trình duyệt ở cả User/Admin. Leaflet và
bộ đọc chi tiết vẫn giữ nguyên instance; zoom/pan, bộ lọc, lựa chọn và Realtime
không bị khởi tạo lại. Hover vẫn đọc snapshot cục bộ. Bấm trạm hoặc tỉnh mở panel
trượt từ bên phải, giữ cùng nội dung và nguồn dữ liệu.

Panel có nút đóng, danh sách địa điểm và cuộn riêng. Escape đóng panel trước,
sau đó thoát toàn màn hình. Mobile hỗ trợ chạm và đóng qua vùng nền. Focus được
giữ trong bản đồ khi toàn màn hình; thoát sẽ khôi phục focus, vị trí trang và
khả năng cuộn. Reduced motion tắt hiệu ứng trượt. Chuyển Historical/điều hướng
kết thúc chế độ toàn màn hình; dữ liệu Gold vẫn độc lập.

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
