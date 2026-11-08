# Kiểm kê chức năng ứng dụng web

> Phạm vi kiểm kê: mã nguồn và tài liệu trong repository, cập nhật ngày 08/11/2026. Tài liệu này mô tả chức năng người dùng nhìn thấy hoặc thao tác được trên giao diện, không mô tả hạ tầng Lakehouse và pipeline xử lý dữ liệu.

## 1. Tổng quan ứng dụng web

Ứng dụng là dashboard chất lượng không khí Việt Nam gồm ba khu vực giao diện:

- **Dashboard User** tại `/user`: theo dõi không khí quanh người dùng, xem dữ liệu thời gian thực, dữ liệu lịch sử, bản đồ, xu hướng, chi tiết tỉnh và phân tích khả năng đối chiếu QCVN.
- **Khu vực Expert** tại `/expert`: route và cơ chế bảo vệ đã có; nội dung phân tích chuyên sâu hiện là trang thông báo đang phát triển.
- **Dashboard Admin/người ra quyết định** tại `/admin`: có toàn bộ nhóm theo dõi không khí, thêm KPI điều hành, xếp hạng tỉnh, chất lượng dữ liệu, chẩn đoán Live và trang phân tích phát thải riêng.

Public `/user` mặc định mở Live; Admin `/admin` mặc định mở Historical và vẫn cho chuyển giữa:

1. **Live Monitoring**: dữ liệu gần thời gian thực từ WAQI và API Ninjas.
2. **Historical Analysis**: dữ liệu Gold đã công bố, chủ yếu từ mô hình CAMS và các chuỗi provider đã công bố.

Ứng dụng đã tích hợp Supabase Auth cho đăng ký, đăng nhập, đăng xuất và khôi phục phiên. Khi quay lại tab, phiên cùng người dùng còn hiệu lực giữ dashboard đã mở trong lúc kiểm tra lại profile; kết quả đổi quyền hoặc vô hiệu hóa vẫn được áp dụng. Quyền ứng dụng lấy từ `public.profiles`: `user` dùng khu vực Public, `expert` vào được Public và Expert, còn `admin` vào được cả ba khu vực. Frontend chặn route trước khi render dashboard; FastAPI kiểm tra token, trạng thái `is_active` và role trước khi phục vụ API quản trị.

### Nguồn và trạng thái dữ liệu

- Live gọi trực tiếp các API `/api/live/*`, có cập nhật bằng Supabase Realtime hoặc SSE relay và có polling dự phòng.
- Historical Admin gọi `/api/admin/dashboard` và một số `/api/gold/*`; bảng Priority Areas gọi riêng `/api/admin/priorities` với năm đánh giá độc lập. Component Historical User còn trong mã nhưng `/user` hiện mở Live.
- Phát thải Admin gọi `/api/admin/emissions/*`.
- Vượt ngưỡng gọi `/api/exceedances/summary`.
- Không có nguồn mock hoặc demo trong đường chạy production. Fixture/mock chỉ xuất hiện trong test; khi nguồn thật không sẵn sàng, UI hiển thị lỗi/rỗng và cho thử lại, không tự thay bằng dữ liệu mẫu.
- GeoJSON ranh giới 34 tỉnh/thành và bản đồ nền là tài nguyên tĩnh phục vụ hiển thị, không phải dữ liệu quan trắc mock.

## 2. Danh sách các trang và chức năng chính

| Route | Đối tượng | Chức năng chính | Kết nối dữ liệu |
| --- | --- | --- | --- |
| `/` | Tất cả | Mở Public Dashboard | Live API và Dashboard/Gold API |
| `/user` | User | Live Monitoring, bản đồ, danh sách địa điểm và lịch sử tại trang chi tiết | Live API và Gold API |
| `/login` | Khách | Đăng nhập bằng email/mật khẩu và điều hướng theo role | Supabase Auth và `public.profiles` |
| `/signup` | Khách | Đăng ký tài khoản mặc định role `user`; hỗ trợ luồng xác nhận email | Supabase Auth và trigger tạo profile |
| `/expert` | Expert/Admin | Placeholder cho khu vực phân tích chuyên sâu | Chưa có API Expert riêng |
| `/admin` | Admin | Giám sát Live, dashboard điều hành lịch sử, KPI, xếp hạng, chất lượng dữ liệu | Live API, Admin Dashboard/Gold API |
| `/user/province/:code` | User | Chi tiết một tỉnh, xu hướng, lịch AQI 12 tháng, dữ liệu môi trường | Dashboard và Gold API |
| `/admin/province/:code` | Admin | Cùng trang chi tiết tỉnh như User, liên kết quay về Admin | Dashboard và Gold API |
| `/user/station` | User | Chi tiết lịch sử WAQI theo trạm, gồm lịch sử CSV native và chuỗi WAQI đã sync/publish khi có dữ liệu | Gold native và provider history API |
| `/admin/station` | Admin | Cùng trang lịch sử trạm như User, liên kết quay về Admin | Gold native và provider history API |
| `/user/exceedances` | User | Kiểm tra dữ liệu có đủ điều kiện đối chiếu QCVN hay không | Exceedance API |
| `/admin/exceedances` | Admin | Như User, thêm KPI tỷ lệ đủ điều kiện và chẩn đoán lý do loại trừ | Exceedance API |
| `/admin/emissions` | Admin | Tổng quan phát thải, ngành/phân ngành và danh sách nguồn phát thải | Admin Emissions API |
| `/admin/operations` | Admin | Giám sát Live và chẩn đoán provider, cache, thu thập, độ phủ | Live API |
| Route khác | Tất cả | Trang “Không tìm thấy”, liên kết về User/Admin | Không cần API |

Điều hướng Admin có **Tổng quan điều hành**, **Phân tích phát thải** và **Giám sát vận hành**. Liên kết **Vượt ngưỡng quy chuẩn** nằm cạnh bộ chọn Live/Historical trên cả User và Admin.

## 3. Chi tiết chức năng Dashboard User

### 3.1. Live Monitoring – “Không khí quanh bạn”

#### Thông tin và thao tác

- Xem trạng thái kết nối: đang kết nối, đã kết nối, kết nối lại, tự động cập nhật hoặc tạm dừng khi tab bị ẩn.
- Xem cảnh báo khi một nguồn không khả dụng, cache suy giảm hoặc hệ thống đang giữ dữ liệu hợp lệ gần nhất.
- Xem thời điểm/độ mới gần nhất của WAQI và API Ninjas.
- Lọc, tìm kiếm và chọn địa điểm từ bản đồ hoặc danh sách.
- Bấm **Cập nhật** để yêu cầu làm mới; đặt lại toàn bộ bộ lọc.
- Mở bản đồ toàn màn hình; thoát bằng nút hoặc phím Escape.

#### Bản đồ Live

- **Bản đồ choropleth tỉnh/thành**: tô màu theo AQI của điểm đại diện API Ninjas; viền đứt biểu thị dữ liệu cũ. Đây là AQI tại điểm đại diện, không phải trung bình toàn tỉnh.
- **Marker trạm WAQI**: hiển thị AQI từng trạm; các trạm gần nhau được gom thành cụm có số lượng, bấm để phóng to hoặc chọn trạm.
- Hover/focus/bấm lên tỉnh hoặc marker để xem thẻ xem trước; bấm bản đồ nền để bỏ chọn tỉnh.
- Thẻ xem trước có liên kết **Xem lịch sử** ở cuối nội dung: trạm WAQI mở lịch sử trạm, tỉnh mở chi tiết lịch sử tỉnh. Liên kết nằm trong chính thẻ hiện có; rê chuột vào thẻ để nhấn không làm thẻ đóng.
- Panel địa điểm User diễn giải AQI theo nguồn. WAQI dùng thang WAQI/US EPA đã công bố khi dữ liệu hợp lệ và mới; API Ninjas giữ số AQI theo nguồn, không áp nhãn sức khỏe khi metadata thang chưa xác minh. Dữ liệu cũ/thiếu không được mô tả là hiện trạng.
- Bấm biểu tượng thông tin cạnh chất ô nhiễm để xem giải thích tiếng Việt về PM2.5, PM10, NO₂, SO₂, CO và O₃ cùng tham khảo WHO.
- Trạm WAQI có bản tin lịch sử chọn 7/30 ngày lịch, chỉ dùng chuỗi WAQI đã publish; tỉnh có bản tin CAMS riêng theo 7/30 ngày quan sát gần nhất. Biểu đồ giữ khoảng thiếu và nêu rõ thời gian/độ phủ, không ghép nguồn.
- Panel User cho phép khám phá Climate TRACE theo tỉnh hoặc bán kính 5/10/20/50 km quanh trạm có tọa độ đã xác minh. Lớp marker độc lập có thể bật/tắt; marker chỉ dùng tọa độ theo từng observation từ 2026 trở đi, còn bản ghi thiếu tọa độ không bị gán vị trí.
- Chú giải phân biệt điểm đại diện API Ninjas, trạm WAQI, thiếu dữ liệu và các dải màu AQI chung.
- Nội dung Live, lịch sử, phát thải và chi tiết tỉnh chỉ hiển thị nhãn, số liệu, nguồn, trạng thái và giải thích cần cho người dùng. Quy tắc lọc, kiểm tra tọa độ, phạm vi publication và chi tiết pipeline thuộc tài liệu kỹ thuật, không hiển thị trong preview, popup, panel hay trạng thái tải.

#### Danh sách và chi tiết địa điểm

- Hai tab **Trạm quan trắc** (WAQI) và **Đại diện địa phương** (API Ninjas), có số lượng từng nhóm.
- Trạm WAQI được nhóm theo tỉnh; có thể mở/thu gọn từng tỉnh hoặc toàn bộ nhóm.
- Mỗi dòng hiển thị tên địa điểm, AQI, độ mới/chất lượng; địa điểm có vấn đề ánh xạ địa lý được cảnh báo.
- Chi tiết địa điểm hiển thị:
  - AQI tổng thể, nguồn, thời điểm và trạng thái chất lượng/độ mới.
  - WAQI: IAQI theo chất ô nhiễm.
  - API Ninjas: AQI theo chất và nồng độ gốc µg/m³.
  - Thời tiết nếu nguồn có: nhiệt độ, độ ẩm, áp suất, gió, hướng gió.
  - Ghi nguồn, liên kết nguồn dữ liệu và cảnh báo “điểm đại diện” hoặc sai lệch vị trí.

### 3.2. Historical Analysis – “Chất lượng không khí”

> Component Historical User còn trong mã nhưng hiện không được route `/user` mở; mô tả bên dưới là khả năng component, không phải chế độ điều hướng Public hiện tại.

#### Thông tin chính

- Bản đồ AQI 34 tỉnh/thành tại cùng phạm vi thời gian.
- Thẻ AQI của phạm vi đang chọn, gồm mức phân loại; nếu chỉ số không phù hợp để tính AQI thì thay bằng thẻ nồng độ hoặc trạng thái thiếu.
- Các thẻ chỉ số ô nhiễm/nồng độ để chuyển nhanh chất đang phân tích.
- Thông tin tỉnh được chọn: AQI, PM2.5, PM10, CO, NO₂, SO₂, O₃, thời điểm, nguồn, chất lượng, độ phủ, chất chi phối và nguồn gốc AQI.
- Thông tin nguồn/phương pháp và metadata của chỉ số đang xem.

#### Chỉ số có thể chọn

Tùy dữ liệu thực tế được API công bố, UI hỗ trợ ba nhóm:

- **Ô nhiễm bề mặt**: AQI, PM2.5, PM10, PM1, NO₂, SO₂, CO, O₃.
- **Tổng cột/AOD**: AOD 550 nm, O₃/NO₂/SO₂/CO tổng cột.
- **Khí tượng**: nhiệt độ 2 m, điểm sương 2 m, áp suất bề mặt, áp suất mực biển, thành phần gió 10 m hướng đông và hướng bắc.

Chỉ số không có trong metadata hoặc bị đánh dấu không khả dụng sẽ không được cho chọn. Đơn vị lấy từ API; giao diện không tự thay giá trị thiếu bằng 0.

#### Biểu đồ, lịch và bảng

- **Biểu đồ xu hướng đường** của chỉ số đang chọn theo giờ/3 giờ/ngày/tháng; có khoảng đứt khi thiếu dữ liệu, tooltip/nhãn quan sát và nút mở rộng phạm vi nếu chỉ có một điểm.
- **Biểu đồ một quan sát** khi chỉ có đúng một mốc, kèm cảnh báo chưa thể xác định xu hướng.
- **Lịch AQI 12 tháng** cho tỉnh được chọn; tô màu từng ngày theo mức AQI, giữ ô thiếu dữ liệu, hiển thị số ngày theo từng mức và cho bấm một ngày để lọc dashboard.
- **So sánh khu vực/lịch sử**: so sánh giá trị trung bình với một tỉnh khác hoặc một năm khác, hiển thị hai giá trị và phần trăm chênh lệch.
- **Bảng chi tiết quan sát**: thời gian, tỉnh/thành, giá trị chỉ số; 50 dòng/trang; xuất toàn bộ dữ liệu đang xem ra CSV.
- Biểu đồ xu hướng hỗ trợ xuất SVG và CSV.

#### Lịch sử trạm và điểm đại diện đã công bố

Khối mở rộng **Lịch sử trạm và điểm đại diện** cho phép:

- Chọn source/series/phương pháp/applicability profile trong timeline Gold đã công bố.
- Chọn PM2.5, PM10, O₃, NO₂, SO₂ hoặc CO.
- Xem bảng địa điểm, nguồn, giờ snapshot, giờ quan trắc, AQI nguồn, AQI theo chất và phương pháp nguồn.
- Phân trang theo cursor. Phần này tách biệt với mô hình CAMS.

### 3.3. Trang chi tiết tỉnh

Trang `/user/province/:code` có:

- Thông tin tổng hợp tỉnh giống thẻ thông tin trên dashboard.
- Chọn chỉ số AQI hoặc các chất ô nhiễm cơ bản được API cung cấp.
- Chọn độ phân giải giờ/ngày; khi chọn một ngày từ lịch có thể xóa ngày để trở về lịch sử chung.
- Biểu đồ xu hướng của tỉnh, có xuất SVG/CSV.
- Lịch AQI 12 tháng. Với nguồn CAMS, cho chuyển giữa **AQI Việt Nam tham chiếu** và **AQI ước tính từ mô hình CAMS**.
- Khi xem hourly hiện tại: khối **Môi trường và khí quyển cùng thời điểm**, hiển thị các metric môi trường, giá trị, đơn vị, tầng/độ cao đại diện và chất lượng.
- Khối **Nguồn và phương pháp**: nguồn dữ liệu, phương pháp AQI, cách tổng hợp thời gian, thời điểm và chất lượng dữ liệu.
- Khi chọn tỉnh từ bản đồ Live, panel chi tiết tỉnh dùng danh sách địa điểm đầy đủ để tìm điểm đại diện và hiển thị lịch sử CAMS; panel địa điểm vẫn tuân theo bộ lọc hiện hành.

### 3.4. Phân tích vượt ngưỡng QCVN

Trang `/user/exceedances` là công cụ kiểm tra **độ phù hợp của dữ liệu để đối chiếu QCVN 05:2023/BTNMT**, chưa phải công cụ xác nhận vi phạm.

- KPI: số bản ghi ứng viên, số bản ghi đủ điều kiện, số địa điểm vượt ngưỡng và số cửa sổ vượt ngưỡng.
- Bảng ứng viên: địa điểm, chất/nguồn, nồng độ gốc, thời điểm và kết quả đánh giá; phân trang 50 dòng.
- Bấm địa điểm để xem các lý do không đủ điều kiện và mở trang chi tiết tỉnh.
- Lịch trung bình 24 giờ: hiện các ngày trong khoảng chọn; hiện tại màu xám/“không đủ dữ liệu”, không coi là ngày đạt chuẩn.
- Khối dòng thời gian giải thích khi chưa có cửa sổ hợp lệ.

**Trạng thái thực tế:** các adapter production hiện không chấp nhận cửa sổ đánh giá nào do chưa xác minh đồng thời nồng độ chuẩn, thể tích tham chiếu và kỳ trung bình. Vì vậy các số vượt ngưỡng là `null`/“Chưa xác định”; giao diện không vẽ đường nồng độ–giới hạn, không tô bản đồ vượt chuẩn và không tạo sự kiện vượt ngưỡng giả.

## 4. Chi tiết chức năng Dashboard Admin

### 4.1. Live Monitoring – “Giám sát vận hành”

Admin có thể mở Live tại `/admin/operations` hoặc qua chế độ Live cũ ở `/admin?mode=live`. Ngoài bản đồ, bộ lọc, danh sách và chi tiết Live, có thêm khối **Chẩn đoán vận hành**:

- KPI theo từng provider: số cấu hình, số địa điểm có AQI hợp lệ, mới, cũ, chưa có, hợp lệ một phần, không hợp lệ và sai lệch địa lý.
- Trạng thái cron/SQL và lượt thu thập gần nhất; số bản ghi thành công/kỳ vọng; thời gian lần thu thập hợp lệ cuối.
- Độ phủ tỉnh theo API Ninjas, WAQI, kết hợp, quan trắc đủ điều kiện và dữ liệu mới.
- Trạng thái cache theo nguồn, tuổi cache, số địa điểm, dữ liệu đã lưu trên máy chủ và lỗi kết nối.
- Bảng chẩn đoán địa điểm: nguồn, AQI, thời điểm/chất lượng, tỉnh khai báo so với vị trí, kiểm tra ánh xạ địa lý và thời điểm thu thập.
- Sắp xếp bảng theo tên hoặc AQI trong từng nguồn.

### 4.2. Historical Analysis – “Tổng quan điều hành”

#### KPI điều hành

1. Giá trị trung bình của chỉ số đang chọn, có trọng số theo số mẫu hợp lệ khi metadata hỗ trợ.
2. AQI tại mốc đã chọn; nếu không có AQI nhưng có cadence nguồn thì thay bằng độ phủ và số mẫu hợp lệ/kỳ vọng.
3. Tỉnh có giá trị chỉ số cao nhất.
4. Số tỉnh có dữ liệu cho chỉ số trong phạm vi lọc.
5. PM2.5 so với cùng kỳ năm trước, gồm phần trăm và hướng tăng/giảm.

#### Không gian và xu hướng

- Bản đồ AQI tỉnh/thành giống User.
- Biểu đồ xu hướng chỉ số theo thời gian.
- **Biểu đồ thanh ngang Top 5 tỉnh** có giá trị cao nhất; bấm thanh để lọc toàn dashboard theo tỉnh.
- Thông tin tỉnh và lịch AQI 12 tháng khi chọn tỉnh.

#### Phân tích chất lượng Gold

Khối **Chất lượng nguồn và phân bố AQI ngày** hiển thị:

- Số mẫu hợp lệ / số giờ kỳ vọng và tỷ lệ độ phủ.
- Số mẫu không dùng được, vắng mẫu, thiếu giá trị, không hợp lệ.
- Tổng lượt dữ liệu AQI theo ngày và số lượng theo từng mức Tốt, Trung bình, Kém, Xấu, Rất xấu, Nguy hại hoặc chưa đủ điều kiện.
- Số khoảng chưa được công bố và bị loại khỏi thống kê.

#### Các tab phân tích Admin

- **Tổng quan**: thấp nhất, cao nhất, số mẫu có giá trị và số vùng báo cáo.
- **Chất ô nhiễm**: danh sách giá trị các chỉ số và biểu đồ xu hướng của chỉ số được chọn.
- **Tỉnh, thành phố**: Priority Areas dùng `/api/admin/priorities`, chọn năm độc lập với khoảng Historical; tìm tỉnh, lọc mức WHO, chọn Top 5/10/tất cả, sắp xếp, mở chi tiết tỉnh và xuất CSV. Bảng hiển thị PM2.5 năm, hạng, mức WHO, thay đổi năm trước và độ phủ; các tỉnh chưa đủ điều kiện nằm riêng với lý do và trung bình mẫu sơ bộ.
- **Ngưỡng chất lượng không khí**: bảng số ngày vượt ngưỡng theo tỉnh và năm, chỉ xuất hiện khi API có tổng hợp cả năm phù hợp.
- **Chất lượng dữ liệu**: số mẫu kỳ vọng, hợp lệ, thiếu/không hợp lệ, số tỉnh có giá trị, tỷ lệ phủ/thiếu, nguồn, độ phân giải, khoảng dữ liệu, đơn vị và chất lượng từng chỉ số.
- **Lịch sử**: so sánh theo tỉnh hoặc năm như User.

**Priority Areas và giới hạn:** endpoint riêng tổng hợp PM2.5 CAMS từ `mart_air_quality_hourly` theo năm lịch Việt Nam, dùng các mẫu gốc hợp lệ với cadence 1 hoặc 3 giờ. Xếp hạng yêu cầu năm hoàn chỉnh, không trùng/sai mốc, chuỗi tương thích và 100% mẫu kỳ vọng; đây là quy tắc đầy đủ dữ liệu thận trọng của sản phẩm, không phải ngưỡng WHO. Đồng hạng theo giá trị gốc; mức WHO là mục tiêu nồng độ, không phải phân loại sức khỏe hay tuân thủ pháp luật. Dữ liệu thiếu giữ riêng, không thay bằng 0. Truy vấn/API/UI đã có kiểm thử fixture nhưng chưa được kiểm thử tích hợp với Trino/publication thật trong môi trường phát triển này; chưa xác nhận năm 2025 hoặc tỉnh nào đủ điều kiện. Chưa có bản đồ WHO.

`/api/admin/dashboard` vẫn trả rỗng `priorityAreas`, `annualProvinceSummaries`, `emissionRecords` và `emissionSectors`; bảng ưu tiên dùng endpoint riêng. Tab QCVN năm vẫn có điều kiện, phát thải dùng `/admin/emissions`.

### 4.3. Trang chi tiết tỉnh Admin

Chức năng giống hoàn toàn trang chi tiết tỉnh User; khác nhau ở liên kết quay về `/admin` và URL chi tiết dùng tiền tố `/admin/province/`.

### 4.4. Phân tích vượt ngưỡng Admin

Có toàn bộ chức năng của User và thêm:

- KPI tỷ lệ bản ghi đủ điều kiện.
- KPI số ngày có trung bình 24 giờ vượt ngưỡng.
- Khối **Chẩn đoán độ phù hợp**: phạm vi dữ liệu và các thanh tiến độ đếm lý do loại trừ; một bản ghi có thể có nhiều lý do.

Các giới hạn hiện tại giống User: chưa có cửa sổ production đủ điều kiện, nên chưa có kết quả vượt ngưỡng dương hoặc biểu đồ sự kiện thực.

### 4.5. Phân tích phát thải

Trang `/admin/emissions` đọc dữ liệu Climate TRACE đã công bố qua API riêng.

#### Tổng quan và ngành

- Chọn chất phát thải CO₂, PM2.5 hoặc SO₂ theo dữ liệu catalog thực tế.
- Chọn kỳ tháng/năm, năm và ngành.
- KPI: tổng giá trị trong các kỳ có dữ liệu; thay đổi so với cùng kỳ năm trước; số kỳ đã có dữ liệu/kỳ vọng; ngành có giá trị cao nhất.
- **Biểu đồ cột theo thời gian**: xu hướng tháng hoặc năm của tổng quốc gia; cột nhạt là kỳ chưa đủ, dấu “—” là thiếu dữ liệu.
- **Biểu đồ thanh ngang cơ cấu theo ngành**; bấm ngành để lọc/phân tích.
- **Biểu đồ thanh ngang theo phân ngành** của ngành đang chọn.
- Xuất SVG và CSV cho các biểu đồ.

Tổng quốc gia, ngành và phân ngành là các cấp tổng hợp riêng, không cộng chồng. Chọn ngành không thay đổi KPI tổng quốc gia.

#### Nguồn phát thải

- Chọn loại **nguồn tại địa điểm cụ thể** hoặc **vùng tổng hợp**.
- Lọc theo năm, ngành và tìm theo mã nguồn.
- KPI: số nguồn/vùng phù hợp, giá trị lớn nhất, số bản ghi chưa đủ kỳ.
- Bảng nguồn: tên theo phân ngành, ID, tỉnh đã xác minh khi có, giá trị theo nguồn, trạng thái kỳ và tọa độ với nguồn điểm; 25 dòng/trang. API Admin tái sử dụng `ProvinceValidator` của Live để đối chiếu polygon, trả mã/tên tỉnh, trạng thái và phiên bản ranh giới.
- Phân trang và xuất CSV của trang hiện tại.

**Giới hạn:** đơn vị Climate TRACE trong dataset hiện chưa được xác minh nên UI giữ nhãn “giá trị theo nguồn”, không tự quy đổi sang tấn hoặc CO₂ tương đương. Nguồn điểm từ 2026 chỉ được gán tỉnh khi tọa độ của chính bản ghi thuộc đúng một polygon; tọa độ thiếu, ngoài vùng hoặc trên ranh giới mơ hồ giữ trạng thái chưa xác minh. Không gán tọa độ năm mới cho dữ liệu trước 2026 hoặc vùng tổng hợp. Admin chưa có bản đồ phát thải; User có lớp marker cho nguồn điểm đủ điều kiện. Dữ liệu phát thải không được dùng để tính AQI.

## 5. Tổng hợp biểu đồ, bản đồ, bảng dữ liệu và KPI

### 5.1. Biểu đồ và bản đồ

| Thành phần | Loại | Trang | Dữ liệu/mục đích | Tương tác |
| --- | --- | --- | --- | --- |
| Bản đồ Live | Choropleth tỉnh + marker/cụm trạm | User/Admin Live | AQI điểm đại diện API Ninjas và trạm WAQI | Hover/focus, chọn tỉnh/trạm, zoom, bỏ chọn, toàn màn hình |
| Bản đồ AQI lịch sử | Choropleth 34 tỉnh/thành | Admin Historical; component User chưa route | AQI tại phạm vi/mốc đã chọn | Hover, chọn tỉnh, ẩn/hiện lớp, zoom, mở chi tiết |
| Xu hướng chỉ số | Đường SVG hoặc một điểm | Admin Historical, chi tiết tỉnh | AQI/nồng độ/khí tượng theo thời gian | Tooltip, mở rộng kỳ, xuất SVG/CSV |
| Xếp hạng tỉnh | Thanh ngang SVG | Admin Historical | Top 5 tỉnh theo chỉ số trung bình kỳ | Chọn thanh để lọc tỉnh, xuất SVG/CSV |
| Cơ cấu ngành | Thanh ngang SVG | Admin Emissions | Giá trị phát thải theo ngành | Chọn ngành, xuất SVG/CSV |
| Phân ngành | Thanh ngang SVG | Admin Emissions | Giá trị phát thải theo phân ngành | Xuất SVG/CSV |
| Xu hướng phát thải | Cột SVG | Admin Emissions | Tổng quốc gia theo tháng/năm | Focus xem nhãn, xuất SVG/CSV |
| Lịch AQI 12 tháng | Calendar heatmap | Historical/chi tiết tỉnh | AQI ngày, mức chất lượng, ngày thiếu | Chọn ngày để lọc; chọn phương pháp CAMS ở trang tỉnh |
| Lịch QCVN 24 giờ | Calendar grid | Exceedances | Trạng thái đủ điều kiện theo ngày | Chọn ngày; hiện tại toàn bộ là chưa xác định |
| Chẩn đoán lý do loại | Progress bar | Admin Exceedances | Số bản ghi theo từng lý do không đủ điều kiện | Chỉ đọc |

### 5.2. Bảng và danh sách

- Danh sách địa điểm Live theo nguồn, nhóm tỉnh và trạng thái.
- Bảng chất ô nhiễm/IAQI/nồng độ trong chi tiết Live.
- Bảng chẩn đoán vận hành Live của Admin.
- Bảng lịch sử provider Gold.
- Bảng chi tiết quan sát Historical, có phân trang và CSV.
- Bảng khu vực ưu tiên Admin (UI có, dữ liệu Gold hiện rỗng).
- Bảng tổng hợp số ngày vượt ngưỡng theo năm (chỉ hiện khi có dữ liệu năm; hiện không có).
- Bảng nguồn/chất lượng từng metric.
- Bảng ứng viên đối chiếu QCVN và phần chi tiết lý do loại.
- Bảng nguồn phát thải, phân trang và CSV.

### 5.3. KPI/thống kê

- **User Historical:** AQI hoặc nồng độ phạm vi chọn; các giá trị chất ô nhiễm/khí tượng; AQI, độ phủ và chất chi phối của tỉnh.
- **Admin Historical:** trung bình chỉ số, AQI/độ phủ, tỉnh cao nhất, số tỉnh có dữ liệu, PM2.5 so với năm trước; min/max/số mẫu/số vùng; thống kê độ phủ và phân bố AQI ngày.
- **Live:** AQI từng địa điểm và thời điểm/độ mới. Admin thêm số lượng theo provider, trạng thái thu thập/cache và độ phủ tỉnh.
- **Exceedances:** ứng viên, đủ điều kiện, địa điểm/cửa sổ/ngày vượt, tỷ lệ đủ điều kiện; các giá trị vượt hiện chưa xác định do không có dữ liệu đủ điều kiện.
- **Emissions:** tổng giá trị, thay đổi năm trước, kỳ có dữ liệu, ngành lớn nhất; số nguồn, giá trị lớn nhất và bản ghi chưa đủ kỳ.

## 6. Tổng hợp bộ lọc và các thao tác tương tác

### 6.1. Live

- Nguồn: tất cả, WAQI, API Ninjas.
- Tỉnh/thành phố.
- Độ mới: mới, cũ, không khả dụng, không hợp lệ hoặc hợp lệ một phần theo dữ liệu trả về.
- Tìm tên trạm/tỉnh/thành phố.
- Cập nhật, đặt lại; bộ lọc được lưu trong query string `live_*`.
- Chuyển tab loại địa điểm, mở/thu gọn nhóm tỉnh, chọn trên danh sách/bản đồ.
- Toàn màn hình, zoom/pan, đóng preview/drawer bằng Escape.

### 6.2. Historical User/Admin

- Độ phân giải: giờ, 3 giờ, ngày, tháng (tùy phạm vi dữ liệu).
- Khu vực: toàn quốc hoặc một tỉnh; ô chọn có tìm kiếm.
- Nhóm dữ liệu và chỉ số cụ thể.
- Khoảng thời gian qua ô nhập/chọn ngày bắt đầu và kết thúc hoặc một thời điểm; với hourly, giá trị mặc định được căn về mốc giờ tròn. Hai mốc không ghi đè lẫn nhau; phần lịch lớn phía dưới đã bỏ.
- Chọn nhanh: 24 giờ, 48 giờ, 7 ngày, 30 ngày, tháng gần nhất, năm gần nhất hoặc toàn bộ lịch sử khi phù hợp.
- Dịch sang khoảng trước/sau; riêng hourly có giờ trước/sau và preset 24h/48h/7 ngày.
- Đặt lại bộ lọc; breadcrumb để quay về toàn quốc.
- Chọn tỉnh trên bản đồ, Top 5, bảng ưu tiên hoặc lịch AQI.
- So sánh theo tỉnh hoặc năm.
- Thu gọn/mở các khối so sánh, chi tiết quan sát, lịch tỉnh, lịch sử provider và thông tin nguồn.
- Xuất CSV; biểu đồ SVG hỗ trợ thêm xuất SVG.

### 6.3. Vượt ngưỡng

- Chế độ Live/Historical; từ ngày/đến ngày.
- Chất: PM2.5, PM10, SO₂, NO₂, O₃, CO, TSP hoặc tất cả chất hỗ trợ.
- Kỳ trung bình: 1 giờ, 8 giờ, 24 giờ, năm.
- Nguồn tương ứng chế độ; mã tỉnh.
- Chính sách hồi cứu hoặc quy chuẩn có hiệu lực tại thời điểm đánh giá.
- Sắp xếp theo địa điểm, chất hoặc nguồn; phân trang; chọn ngày và mở chi tiết ứng viên.

### 6.4. Phát thải

- Chất phát thải; kỳ tháng/năm; năm; ngành/phân ngành.
- Chọn ngành trực tiếp trên biểu đồ.
- Loại nguồn điểm/vùng tổng hợp; năm nguồn; ngành nguồn; tìm mã nguồn.
- Chuyển tab Tổng quan và ngành/Nguồn phát thải; phân trang và xuất dữ liệu.

## 7. Bảng đánh giá trạng thái triển khai các chức năng

Quy ước: **Hoạt động qua API** = UI có đường gọi backend thật; việc có dữ liệu tại thời điểm chạy còn phụ thuộc nguồn/publication. **Có UI, dữ liệu rỗng/giới hạn** = component hoạt động nhưng backend hiện không cung cấp kết quả cần thiết. **Chỉ có trong mã/tài liệu** = không phải chức năng đang truy cập được trên route hiện tại.

| Chức năng | Có giao diện | Nối Backend API | Mock production | Trạng thái thực tế |
| --- | ---: | ---: | ---: | --- |
| Chuyển Live/Historical | Có | Có | Không | Hoạt động |
| Live User: bản đồ, danh sách, chi tiết | Có | Có, `/api/live/*` | Không | Hoạt động khi Live DB/cache khả dụng |
| Air Quality Insights và giải thích chất ô nhiễm | Có | Có, `/api/live/locations/{id}/insights`; nội dung chất tĩnh có nguồn tham khảo | Không | WAQI phân loại theo thang đã công bố; API Ninjas không gán mức sức khỏe khi thiếu metadata thang |
| Bản tin AQI 7/30 ngày | Có | Có, `/api/gold/provider/history*`, `/api/gold/history*` | Không | Chỉ dùng chuỗi WAQI của trạm hoặc CAMS cấp tỉnh, giữ riêng nguồn và ngày thiếu |
| Climate TRACE theo tỉnh/gần trạm | Có | Có, `/api/public/emissions/*` | Không | Chỉ tọa độ per-observation từ 2026; cần publication nguồn phù hợp; không kết luận nhân quả |
| Live Admin diagnostics | Có | Có, response Live summary/cache | Không | Hoạt động; chỉ Admin UI hiển thị |
| Historical User | Có | Có, `/api/dashboard`, `/api/gold/*` | Không | Hoạt động khi có Gold publication/Trino |
| Historical Admin KPI/bản đồ/xu hướng/xếp hạng | Có | Có, `/api/admin/dashboard`, `/api/gold/*` | Không | Hoạt động với dữ liệu Gold |
| So sánh tỉnh/năm | Có | Có; có thể gọi thêm dashboard request | Không | Hoạt động; hiển thị rỗng nếu ngoài phạm vi nguồn |
| Bảng quan sát và xuất CSV/SVG | Có trong Historical User component | Dùng dữ liệu API đã tải | Không | Đã bỏ bảng quan sát khỏi Historical Admin; biểu đồ vẫn có xuất CSV/SVG |
| Trang chi tiết tỉnh và môi trường | Có | Có, dashboard, calendar, environmental | Không | Hoạt động; môi trường chỉ tải ở hourly hiện tại |
| Lịch AQI 12 tháng | Có | Có, `/api/gold/provinces/:code/aqi-calendar` | Không | Hoạt động; giữ ngày thiếu là thiếu |
| Lịch sử provider Gold | Có | Có, `/api/gold/provider/history*` | Không | Hoạt động khi có scope provider đã công bố |
| Chất lượng/Phân bố AQI Gold | Có | Có, history quality/distribution | Không | Hoạt động khi timeline Gold hợp lệ |
| Bảng khu vực ưu tiên Admin | Có | Có, `/api/admin/priorities` | Không | Đã nối truy vấn Gold và UI; chưa kiểm thử tích hợp publication/Trino thật; dữ liệu không đủ điều kiện không xếp hạng |
| QCVN tổng hợp năm trong tab Admin | Có điều kiện | Contract có nhưng Gold trả `[]` | Không | Tab bị ẩn do không có annual summary |
| Phát thải nhúng trong Admin dashboard | Bộ lọc/component phụ có trong mã | `/api/admin/dashboard` trả mảng rỗng | Không | Không xuất hiện/không có dữ liệu |
| Trang phát thải riêng | Có | Có, `/api/admin/emissions/*` | Không | Hoạt động khi channel phát thải có publication |
| Phân tích vượt ngưỡng | Có | Có, `/api/exceedances/summary` | Không | Workspace kiểm tra eligibility hoạt động; chưa có cửa sổ đủ điều kiện |
| Biểu đồ/sự kiện vượt ngưỡng dương | Không | Backend trả danh sách sự kiện rỗng/null | Không | Chưa triển khai cho dữ liệu production hiện có |
| Đăng ký/đăng nhập/đăng xuất và khôi phục phiên | Có | Supabase Auth + `public.profiles` | Không | Đã triển khai; cần cấu hình URL/publishable key và schema Supabase |
| Phân quyền Expert/Admin | Có route guard | FastAPI kiểm tra token/profile/role trên API đặc quyền | Không | Đã triển khai nền tảng; Expert hiện là placeholder |
| `PollutionAnalytics` nâng cao và `/api/dashboard/analytics` | Component/API có trong repository | Có API, nhưng component không được route/import vào trang | Không | Không phải chức năng web hiện hành |

## 8. Những chức năng còn thiếu hoặc chưa hoàn thiện

Chỉ liệt kê các khoảng trống xác nhận được từ code và tài liệu hiện tại:

1. **Xác thực cần hoàn tất kiểm thử tích hợp với Supabase thật.** Code đăng ký, đăng nhập, phiên, route guard và quyền API đã có; môi trường triển khai vẫn phải cấu hình Auth, bảng `profiles`, RLS và trigger tạo profile. Chưa có quên mật khẩu, MFA, audit hoặc giao diện quản lý tài khoản.
2. **Expert mới có route và placeholder.** Chưa có các chức năng phân tích chuyên sâu hoặc API Expert riêng.
3. **Priority Areas cần xác minh tích hợp Gold.** Endpoint và UI đã triển khai với fixture, nhưng chưa kiểm tra được Trino/publication thực tế hoặc xác nhận tỉnh nào đạt quy tắc đủ 100% mẫu. Chưa có bản đồ WHO; không kết hợp phát thải/ngày vượt vào xếp hạng.
4. **Tab ngưỡng chất lượng không khí theo năm chưa khả dụng.** Gold trả `annualProvinceSummaries: []`, nên tab chỉ có điều kiện và hiện bị ẩn.
5. **Phát thải chưa tích hợp vào dashboard không khí theo tỉnh.** `/api/admin/dashboard` trả `emissionRecords` và `emissionSectors` rỗng. Trang phát thải riêng có đối chiếu nguồn điểm đủ tọa độ từ 2026 với 34 tỉnh; vùng tổng hợp không được gán tỉnh và Admin chưa có bản đồ nguồn.
6. **Đơn vị phát thải chưa được xác minh.** UI không thể trình bày chắc chắn dưới dạng tấn hay CO₂ tương đương và chỉ cho so sánh trong cùng chất/nguồn.
7. **Phân tích vượt ngưỡng mới hoàn thiện phần kiểm tra eligibility.** Chưa có nguồn production chứng minh đủ điều kiện QCVN; do đó chưa có kết quả dương, biểu đồ nồng độ so với giới hạn, xếp hạng, phân bố mức vượt, bản đồ vượt ngưỡng hay timeline sự kiện thực.
8. **`PollutionAnalytics` nâng cao chưa được gắn vào giao diện.** Repository có component và API analytics, nhưng không có route/import sử dụng trong các trang hiện hành, nên không tính là chức năng người dùng đang sử dụng được.
9. **Không có fallback dữ liệu mẫu.** Đây là giới hạn vận hành có chủ đích: thiếu Live DB, Trino hoặc Gold publication sẽ cho lỗi/rỗng thay vì tự hiển thị dữ liệu demo.

## Đối chiếu User và Admin

| Nhóm | Giống nhau | Khác nhau |
| --- | --- | --- |
| Live | Chung nguồn, bộ lọc, bản đồ, danh sách và chi tiết địa điểm | Admin có chẩn đoán provider, cache, thu thập, độ phủ và bảng kiểm tra vị trí |
| Historical | Chung component lọc, bản đồ, xu hướng, lịch tỉnh, thông tin tỉnh, so sánh và lịch sử provider; bảng quan sát không còn trên Admin | User nhấn mạnh AQI/nồng độ dễ đọc; Admin thêm 5 KPI, Top 5 tỉnh, thống kê Gold và các tab phân tích/chất lượng |
| Chi tiết tỉnh | Cùng component và dữ liệu | Chỉ khác đường dẫn quay về và tiền tố URL |
| Vượt ngưỡng | Chung bộ lọc, KPI cơ bản, bảng ứng viên, lịch và chi tiết | Admin thêm tỷ lệ đủ điều kiện, số ngày vượt và biểu đồ chẩn đoán lý do loại |
| Phát thải | Không có ở User | Admin có trang riêng `/admin/emissions` |

