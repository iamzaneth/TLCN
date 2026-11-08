# ĐẶC TẢ VÀ ĐỀ XUẤT PHÁT TRIỂN CHỨC NĂNG WEBSITE CLKK

**Mô hình ba khu vực: Public – Expert – Admin / Leadership**  
**Phiên bản:** 1.0  
**Ngày lập:** 06/11/2026  
**Loại tài liệu:** Kiểm kê hiện trạng + phân tích khoảng trống + đặc tả chức năng đề xuất + lộ trình triển khai  
**Phạm vi:** Chức năng người dùng truy cập, xem, phân tích, thao tác hoặc xuất kết quả trên **website**; chỉ nhắc tới API và yêu cầu dữ liệu ở mức cần thiết để hiện thực hóa chức năng, **không mô tả hạ tầng Lakehouse và pipeline ETL/ELT**.

> **Căn cứ:** Tài liệu *Kiểm kê chức năng ứng dụng web* do người dùng cung cấp, ghi nhận trạng thái repository ngày 06/11/2026. Tài liệu này **không phải kết quả kiểm tra lại mã nguồn**. Các nhận định về tính năng *đã có* được kế thừa từ bản kiểm kê đó; các mục *đề xuất* là phương án thiết kế, chưa được xác nhận đã triển khai.
>
> 
> **Quy ước trạng thái:** `ĐÃ CÓ` = bản kiểm kê xác nhận có UI và/hoặc API; `GIỚI HẠN` = có giao diện/contract nhưng kết quả bị giới hạn bởi dữ liệu hoặc chưa khả dụng; `CHƯA CÓ` = bản kiểm kê xác nhận chưa có; `ĐỀ XUẤT` = nên triển khai; `ĐIỀU KIỆN` = chỉ triển khai sau khi xác minh nguồn, tính hợp lệ hoặc phương pháp.
>
> **Nguyên tắc khoa học:** Không lấy dữ liệu thiếu làm 0; không gọi dữ liệu mô hình là quan trắc; không suy ra nhân quả từ tương quan; không kết luận vượt quy chuẩn nếu chưa xác minh đủ loại đại lượng, đơn vị, kỳ trung bình, độ phủ và điều kiện áp dụng. Các ví dụ tính năng không đồng nghĩa hệ thống hiện có dữ liệu để chạy chúng.

> **Cập nhật trạng thái mã nguồn 08/11/2026:** Blueprint giữ các phương án và nhận định của thời điểm lập làm bối cảnh thiết kế. Đối chiếu trạng thái hiện hành trong [WEB_FEATURES.md](WEB_FEATURES.md). Các điểm đã thay đổi: Supabase Auth/RBAC đã có; `/admin` mặc định Historical và có `/admin/operations`; Priority Areas đã dùng `GET /api/admin/priorities` độc lập năm, nhưng chưa kiểm thử tích hợp với Trino/publication thật; nguồn điểm Climate TRACE từ 2026 có thể được kiểm tra tỉnh qua polygon. Các đề xuất khác không mặc nhiên đã triển khai. Quy tắc Priority Areas hiện hành là PM2.5 CAMS theo năm và WHO 2021, không dùng điểm đa tiêu chí.

---

## MỤC LỤC

1. Mục tiêu, đối tượng và định hướng sản phẩm
2. Hiện trạng website theo tài liệu kiểm kê
3. Mô hình ba nhóm người dùng và ranh giới nghiệp vụ
4. Kiến trúc chức năng, điều hướng và phân quyền đề xuất
5. Đặc tả khu vực Public – Người dùng thông thường
6. Đặc tả khu vực Expert – Chuyên gia phân tích
7. Đặc tả khu vực Admin / Leadership – Quản trị và lãnh đạo
8. Danh mục biểu đồ, bản đồ, bảng và báo cáo
9. Phương pháp tính toán, điều kiện khoa học và quy tắc hiển thị
10. Khả năng dữ liệu, yêu cầu API và hợp đồng kết quả
11. Chức năng dùng chung, UX/UI, tiếp cận và chất lượng sản phẩm
12. Đăng nhập, phân quyền, bảo mật và quản lý phiên
13. Backlog ưu tiên, phụ thuộc và lộ trình phát triển
14. Tiêu chí nghiệm thu và kịch bản kiểm thử
15. Rủi ro, giới hạn và những điều không nên tuyên bố
16. Bộ chỉ số đánh giá mức hoàn thiện website
17. Danh sách công việc có thể giao cho nhóm phát triển
18. Phụ lục: Ma trận đối chiếu chức năng và thuật ngữ

---

# 1. MỤC TIÊU, ĐỐI TƯỢNG VÀ ĐỊNH HƯỚNG SẢN PHẨM

## 1.1. Vấn đề cần giải quyết

Website CLKK hiện có năng lực trình bày dữ liệu chất lượng không khí Việt Nam theo thời gian và không gian, nhưng nhiều chức năng mới dừng tại **quan sát và tổng hợp**. Hai khu vực `/user` và `/admin` còn chia sẻ phần lớn luồng sử dụng; khu vực chuyên gia chưa tồn tại; quản trị/lãnh đạo chưa có đủ công cụ để chuyển từ “biết số liệu” sang “xác định vấn đề cần ưu tiên”. Đồng thời, một số phần có UI nhưng thiếu dữ liệu đủ điều kiện để sinh ra kết quả thật.

Mục tiêu nâng cấp không phải là tăng số biểu đồ một cách cơ học, mà xây dựng ba trải nghiệm có giá trị khác nhau:

- **Public – Inform:** Giúp mọi người biết **chất lượng không khí tại nơi quan tâm như thế nào**, dữ liệu đến từ đâu, mới đến mức nào và có ý nghĩa gì.
- **Expert – Analyze:** Giúp nhà phân tích **khám phá cấu trúc dữ liệu**, định lượng biến động, so sánh nguồn, tìm mối liên hệ, kiểm định độ tin cậy và xuất dữ liệu tái lập được.
- **Admin / Leadership – Decide:** Giúp nhà quản lý **giám sát tình hình, nhận diện khu vực đáng ưu tiên, theo dõi thay đổi, tổng hợp báo cáo và giải thích căn cứ**.

## 1.2. Mục tiêu cụ thể

1. Phân ranh giới tính năng công khai và tính năng cần đăng nhập bằng quyền thực sự ở backend.
2. Kế thừa chức năng hiện có, tránh làm lại các bản đồ, biểu đồ hoặc API đã sử dụng được.
3. Mở rộng phân tích sang **phân bố thống kê, mùa vụ, đa biến, không gian, chất lượng dữ liệu, so sánh mô hình – quan trắc**, theo mức độ phù hợp của dữ liệu.
4. Biến khu vực Admin từ một dashboard “nhiều KPI” thành hệ thống hỗ trợ ưu tiên và báo cáo.
5. Chỉ kích hoạt kết luận QCVN, so sánh chéo nguồn hoặc so sánh phát thải theo tỉnh khi dữ liệu đủ điều kiện và phương pháp được công bố minh bạch.
6. Có khả năng xuất kết quả, truy xuất bộ lọc và phương pháp, để số liệu có thể kiểm chứng.

## 1.3. Nguyên tắc thiết kế

- **Người dùng dẫn dắt giao diện:** Public ít thuật ngữ, Expert có kiểm soát tham số, Leadership nhiều kết luận tổng hợp.
- **Khác nhau về quyết định, không chỉ về quyền truy cập:** Không biến `/expert` thành bản sao của `/admin`.
- **Chỉ dùng dữ liệu thực đã công bố:** Không âm thầm lấp dữ liệu trống bằng giá trị giả, dữ liệu demo hay phép nội suy không được ghi chú.
- **Giải thích được:** KPI nào cũng có định nghĩa, đơn vị, mốc thời gian, bộ lọc, nguồn và trạng thái chất lượng.
- **Có thể tái sử dụng:** Các biểu đồ dùng chung component và hợp đồng API; khác nhau ở cấu hình và quyền.
- **Triển khai theo lợi ích / phụ thuộc:** Ưu tiên phương pháp dùng được với dữ liệu đã có; để những phân tích phức tạp vào giai đoạn sau.

# 2. HIỆN TRẠNG WEBSITE THEO TÀI LIỆU KIỂM KÊ

## 2.1. Các route được ghi nhận

| Route hiện có | Vai trò giao diện | Chức năng | Trạng thái / ghi chú |
|---|---|---|---|
| `/user` | User | Live Monitoring; lịch sử qua chi tiết tỉnh/trạm | ĐÃ CÓ; không yêu cầu đăng nhập; Historical User component chưa route |
| `/admin`, `/` | Admin | Live, Historical, KPI, Top 5, các tab phân tích và chất lượng | ĐÃ CÓ UI; hiện **chưa được bảo vệ bằng xác thực/phân quyền** |
| `/user/province/:code` | User | Chi tiết tỉnh, trend, lịch AQI 12 tháng, môi trường | ĐÃ CÓ |
| `/admin/province/:code` | Admin | Chi tiết tỉnh gần giống User | ĐÃ CÓ; khác đường dẫn quay về |
| `/user/exceedances` | User | Kiểm tra tính đủ điều kiện đối chiếu QCVN | ĐÃ CÓ nhưng GIỚI HẠN đầu ra |
| `/admin/exceedances` | Admin | Như User, thêm chẩn đoán độ phù hợp | ĐÃ CÓ nhưng GIỚI HẠN đầu ra |
| `/admin/emissions` | Admin | Phát thải theo ngành, phân ngành, nguồn | ĐÃ CÓ; giới hạn đơn vị và ánh xạ không gian |
| Route khác | Tất cả | 404 | ĐÃ CÓ |
| `/expert...` | Expert | Chưa có trong bản kiểm kê | CHƯA CÓ |

**Lưu ý:** Trong bản kiểm kê, root `/` dẫn tới Admin. Sau khi bổ sung quyền truy cập, **đề xuất** đổi `/` thành trang công khai hoặc chuyển hướng về `/user`; không để người chưa đăng nhập nhìn thấy một khu vực vốn dành cho quản lý.

## 2.2. Chức năng Public hiện có (không cần xây dựng lại từ đầu)

### Live Monitoring

- Trạng thái kết nối, cập nhật gần thời gian thực qua cơ chế realtime/stream hoặc polling dự phòng; hiển thị nguồn suy giảm, thời điểm cập nhật và độ mới.
- Bản đồ 34 tỉnh tô theo **điểm đại diện API Ninjas**; có chỉ báo dữ liệu cũ. Không được hiểu là AQI trung bình tỉnh.
- Trạm WAQI dạng marker/cụm marker; xem chi tiết AQI, IAQI, nguồn, thời điểm và cảnh báo vị trí.
- Danh sách hai loại địa điểm: **Trạm quan trắc** và **Đại diện địa phương**; nhóm theo tỉnh, tìm kiếm, lọc, sắp xếp/thu gọn.
- Chọn địa điểm trên bản đồ/danh sách, zoom, xem preview, mở toàn màn hình, làm mới và đặt lại bộ lọc.
- Chi tiết chất ô nhiễm; khi có dữ liệu thì xem nhiệt độ, độ ẩm, áp suất, gió, hướng gió.
- Panel User có Air Quality Insights rule-based: chỉ phân loại WAQI theo thang đã công bố khi AQI hợp lệ và mới; không áp thang WAQI cho API Ninjas nếu chưa có metadata xác nhận. Chất chi phối chỉ lấy khi nhà cung cấp nêu rõ.
- Có popover giải thích PM2.5, PM10, NO₂, SO₂, CO, O₃ với nội dung tham khảo WHO.
- Có bản tin lịch sử 7/30 ngày: trạm dùng WAQI provider history; tỉnh dùng CAMS riêng. Nêu số ngày có quan sát, khoảng ngày và giới hạn dữ liệu; không ghép nguồn hoặc thay ngày thiếu bằng 0.
- Có nguồn Climate TRACE theo tỉnh và gần trạm, API Public riêng; khoảng cách Haversine với bán kính 5/10/20/50 km; lớp marker độc lập có thể bật/tắt.
- Không gian phát thải chỉ dùng tọa độ lưu trên chính observation từ 2026 trở đi, kiểm tra tọa độ và polygon tỉnh. Dữ liệu trước 2026 không kế thừa tọa độ mới; unit chưa xác minh bị ẩn; gần trạm không chứng minh đang phát thải hoặc gây AQI.

### Historical Analysis

- Bản đồ AQI theo 34 tỉnh, thẻ chỉ số và chi tiết tỉnh.
- Chọn nhóm chỉ số bề mặt (AQI, PM2.5, PM10, PM1, NO₂, SO₂, CO, O₃), tổng cột/AOD hoặc khí tượng **theo metadata khả dụng**.
- Chọn thời gian, độ phân giải giờ/3 giờ/ngày/tháng tùy dữ liệu, tỉnh/thành và nguồn.
- Biểu đồ xu hướng; giữ khoảng trống khi thiếu dữ liệu; xử lý trường hợp chỉ có một quan sát.
- Lịch AQI 12 tháng; chọn ngày để lọc dashboard.
- So sánh một tỉnh khác hoặc một năm khác theo giá trị trung bình và phần trăm thay đổi.
- Bảng quan sát phân trang 50 dòng; xuất CSV; biểu đồ xuất CSV/SVG.
- Bảng lịch sử provider đã công bố, chọn source/series/phương pháp và xem snapshot, thời gian quan trắc, AQI nguồn.
- Trang chi tiết tỉnh gồm xu hướng, lịch, nguồn/phương pháp và khối môi trường cùng thời điểm ở điều kiện hỗ trợ.

### QCVN

- Bộ lọc chất, kỳ trung bình, nguồn, tỉnh, thời gian; bảng ứng viên và lý do không đủ điều kiện.
- Hiện chưa có cửa sổ production được xác minh đủ điều kiện, do đó **không có cơ sở hiển thị số trường hợp vượt chuẩn thực tế**.

## 2.3. Chức năng Admin hiện có

- Toàn bộ lớp Live của User và thêm chẩn đoán provider, cache, tình trạng thu thập, độ phủ theo nguồn, kiểm tra ánh xạ địa lý.
- Historical có KPI trung bình, AQI/độ phủ, tỉnh cao nhất, số tỉnh có dữ liệu, PM2.5 so với cùng kỳ năm trước.
- Biểu đồ Top 5 tỉnh theo chỉ số, thống kê chất lượng dữ liệu, số mẫu hợp lệ/kỳ vọng, phân bố mức AQI ngày.
- Các tab: Tổng quan, Chất ô nhiễm, Tỉnh/thành phố, Ngưỡng chất lượng không khí, Chất lượng dữ liệu, Lịch sử.
- Trang phát thải riêng: chọn CO₂/PM2.5/SO₂ khi có dữ liệu; KPI, xu hướng tháng/năm, cơ cấu ngành và phân ngành; bảng nguồn điểm/vùng tổng hợp, lọc, phân trang, CSV/SVG.

## 2.4. Các giới hạn đã được xác nhận (cần xử lý trước khi quảng bá chức năng)

| Mã | Giới hạn hiện tại | Hệ quả trên website | Yêu cầu xử lý |
|---|---|---|---|
| G01 | Supabase Auth và RBAC đã có | Route/API Admin có kiểm tra profile và role | Tiếp tục kiểm thử tích hợp với Supabase thật |
| G02 | `/api/admin/dashboard` còn trả `priorityAreas: []`; bảng dùng `/api/admin/priorities` riêng | Có UI và truy vấn năm CAMS; dữ liệu thiếu tách riêng | Kiểm thử Trino/publication thực, kiểm tra độ phủ từng tỉnh và hiệu năng |
| G03 | `annualProvinceSummaries` trả `[]` | Tab tổng hợp QCVN năm bị ẩn | Chỉ bật khi có dữ liệu năm thực và phương pháp đủ điều kiện |
| G04 | `emissionRecords`, `emissionSectors` trong Admin Dashboard trả rỗng | Phát thải chưa tích hợp vào dashboard tỉnh | Dùng trang phát thải độc lập trước; nghiên cứu liên kết sau |
| G05 | Đơn vị Climate TRACE trong tập hiện tại chưa xác minh | Không được khẳng định tấn hoặc CO₂e | Xác minh metadata và đơn vị nguồn |
| G06 | Climate TRACE Gold chưa có `admin_code` cho nguồn điểm; điểm cần kiểm tra với ranh giới tỉnh tại request time | Nguồn có tọa độ theo observation từ 2026 được kiểm tra với polygon tỉnh; vùng tổng hợp và bản ghi thiếu tọa độ vẫn không phân bổ được | Chỉ bật nguồn/tỉnh khi point-in-polygon trả đúng một polygon; không suy diễn địa chỉ/nhà máy |
| G07 | QCVN chưa có cửa sổ production đạt điều kiện | Không có sự kiện/biểu đồ vượt chuẩn thật | Giữ `Chưa xác định` và giải thích lý do |
| G08 | `PollutionAnalytics` và `/api/dashboard/analytics` có mã nhưng chưa gắn route | Không phải chức năng web đang sử dụng | Kiểm tra khả năng tái sử dụng trước khi tạo module Expert |
| G09 | Không có fallback mock production | Nguồn không sẵn sàng dẫn đến trang rỗng/lỗi | Thiết kế empty/error state rõ ràng, không ngụy tạo số liệu |

## 2.5. Đánh giá khoảng trống theo tầng phân tích

| Tầng giá trị | Khả năng hiện tại | Khoảng trống |
|---|---|---|
| Theo dõi / mô tả | Mạnh: bản đồ, trend, lịch, Top 5, bảng | Chưa thân thiện tối đa cho người phổ thông |
| Phân tích phân bố | Min/max, trung bình, một số KPI | Thiếu median, phân vị, Box Plot, mật độ/phân bố |
| Phân tích mùa vụ | Có lịch AQI | Chưa tổng hợp chu kỳ tháng/mùa/giờ một cách có hệ thống |
| Tương quan / đa biến | Có nhiều biến riêng lẻ | Thiếu ma trận tương quan, scatter, phân tích trễ |
| Đánh giá dữ liệu mô hình | Có mô hình và dữ liệu provider | Thiếu bài toán ghép cặp và sai số thực chứng |
| Phân tích không gian thay đổi | Có choropleth theo mốc | Thiếu bản đồ chênh lệch hai kỳ và bản đồ xu hướng |
| Hỗ trợ quyết định | Có KPI và Top 5 | Thiếu ưu tiên có giải thích, báo cáo, theo dõi mục tiêu |
| Phân tích quy chuẩn | Có workspace eligibility | Chưa có dữ liệu hợp lệ để đưa ra kết quả vượt quy chuẩn |
| Phân tích phát thải | Có dashboard theo ngành/nguồn | Thiếu chuẩn đơn vị, liên kết vùng, phân tích cùng chất lượng không khí |

# 3. MÔ HÌNH BA NHÓM NGƯỜI DÙNG VÀ RANH GIỚI NGHIỆP VỤ

## 3.1. Public – Người dùng thông thường

**Mục tiêu:** Trả lời nhanh “Không khí tại nơi tôi quan tâm hiện thế nào?”, “Diễn biến gần đây ra sao?”, “Thông số này nghĩa là gì?”.

**Đặc điểm:** Không bắt buộc đăng nhập; thời gian thao tác ngắn; ưu tiên điện thoại; cần ngôn ngữ dễ hiểu, mức AQI, ngày giờ và nguồn minh bạch; không nên buộc đọc dữ liệu phân tích nâng cao.

**Luồng điển hình:** Mở website → tìm tỉnh → xem Live và độ mới → xem chất chi phối → chuyển lịch sử 7/30 ngày → mở chi tiết / giải thích → chia sẻ liên kết.

## 3.2. Expert – Chuyên gia môi trường / nhà nghiên cứu / nhà phân tích dữ liệu

**Mục tiêu:** Tìm hiểu phân bố, xu hướng, tính mùa vụ, quan hệ giữa biến, khác biệt giữa nguồn và độ tin cậy của kết quả.

**Đặc điểm:** Đăng nhập; cần bộ lọc nhiều chiều; chọn phương pháp thống kê; xuất dữ liệu và thông tin tái lập; phân biệt chặt loại chỉ số, đơn vị, nguồn, độ phân giải và chất lượng.

**Luồng điển hình:** Đăng nhập → tạo phiên phân tích → chọn chất/tỉnh/nguồn/thời gian → kiểm tra độ phủ → chọn phân tích → xem biểu đồ và bảng số → điều chỉnh tham số → lưu cấu hình → xuất kết quả.

**Cảnh báo quan trọng:** Expert không tự động có quyền quản lý tài khoản, xem nhật ký quản trị hoặc thay đổi dữ liệu công bố.

## 3.3. Admin / Leadership – Hai nhánh cùng một khu vực lớn

**Lãnh đạo / người ra quyết định:** Quan tâm xu hướng, vấn đề ưu tiên, ngành phát thải lớn, thay đổi theo giai đoạn, rủi ro và báo cáo tổng hợp.

**Quản trị vận hành:** Quan tâm kết nối provider, lỗi dữ liệu, chất lượng thu thập, cache, độ phủ, trạng thái API và quyền người dùng.

**Đề xuất:** Trong lần nâng cấp đầu có thể giữ cả hai ở `/admin`, nhưng tách menu **Điều hành** và **Vận hành**. Nếu dự án mở rộng, nên phân quyền `leader` và `operator` khác nhau ngay từ thiết kế RBAC.

## 3.4. Ranh giới giữa ba khu vực

| Câu hỏi | Public | Expert | Leadership / Admin |
|---|---|---|---|
| “AQI tại địa phương hiện bao nhiêu?” | Trọng tâm | Có thể tham chiếu | Chỉ là bối cảnh |
| “Xu hướng tuần qua tăng hay giảm?” | Bản tóm tắt dễ hiểu | Kiểm tra chuỗi và phương pháp | Xem tổng hợp theo tỉnh/vùng |
| “Có tính mùa vụ hay không?” | Không cần bắt buộc | Trọng tâm | Chỉ xem kết luận tổng hợp |
| “Hai biến có quan hệ thống kê như thế nào?” | Không cần | Trọng tâm | Không trình bày tương quan như nguyên nhân |
| “Chất lượng dữ liệu có đủ?” | Chỉ báo đơn giản | Chẩn đoán chi tiết | KPI chất lượng phục vụ điều hành |
| “Tỉnh nào cần ưu tiên?” | Không phải chức năng chính | Cung cấp chứng cứ phân tích | Trọng tâm |
| “Provider nào lỗi, cache bao lâu?” | Chỉ báo sự cố giản lược | Có thể xem tình trạng nguồn | Operator phụ trách |
| “Ai có quyền vào hệ thống?” | Không | Không | Admin tài khoản |

# 4. KIẾN TRÚC CHỨC NĂNG, ĐIỀU HƯỚNG VÀ PHÂN QUYỀN ĐỀ XUẤT

## 4.1. Sơ đồ chức năng mức cao

```text
WEB CLKK
|
+-- Public /user (không yêu cầu đăng nhập)
|   +-- Tổng quan chất lượng không khí
|   +-- Live Monitoring
|   +-- Lịch sử và xu hướng cơ bản
|   +-- Chi tiết tỉnh / trạm
|   +-- Giải thích AQI / Nguồn dữ liệu
|   +-- Theo dõi địa điểm (tùy chọn)
|   +-- Đối chiếu quy chuẩn: trạng thái và điều kiện
|
+-- Expert /expert (đăng nhập, vai trò expert)
|   +-- Workspace / phiên phân tích
|   +-- Chuỗi thời gian nâng cao
|   +-- Thống kê phân bố / mùa vụ
|   +-- Tương quan ô nhiễm - khí tượng
|   +-- So sánh không gian
|   +-- Đánh giá mô hình - quan trắc (có điều kiện)
|   +-- Phát hiện bất thường
|   +-- Đối chiếu chuẩn / độ phù hợp dữ liệu
|   +-- Phát thải: phân tích khám phá (có điều kiện)
|   +-- Xuất dữ liệu, lưu cấu hình, báo cáo nghiên cứu
|
+-- Admin /admin (đăng nhập, vai trò admin/leader/operator)
    +-- Điều hành tổng quan
    +-- Khu vực ưu tiên
    +-- Biến động chất lượng không khí
    +-- Phát thải và nguồn trọng điểm
    +-- QCVN và trạng thái tuân thủ dữ liệu
    +-- Báo cáo điều hành
    +-- Vận hành dữ liệu (operator)
    +-- Quản lý người dùng và quyền (admin)
```

## 4.2. Route đề xuất

| Route | Tên trang | Quyền tối thiểu | Tình trạng |
|---|---|---|---|
| `/` | Trang giới thiệu / chuyển vào `/user` | Public | ĐỀ XUẤT điều chỉnh |
| `/user` | Tổng quan Public | Public | ĐÃ CÓ |
| `/user/province/:code` | Chi tiết tỉnh | Public | ĐÃ CÓ |
| `/user/exceedances` | Điều kiện đối chiếu QCVN | Public | ĐÃ CÓ, GIỚI HẠN |
| `/user/learn` | Giải thích AQI, nguồn, độ mới, giới hạn | Public | ĐỀ XUẤT |
| `/user/compare` | So sánh đơn giản 2 địa điểm | Public | ĐỀ XUẤT mở rộng UI hiện có |
| `/login`, `/forgot-password` | Đăng nhập / khôi phục | Khách | CHƯA CÓ |
| `/expert` | Trang chủ workspace | Expert | ĐỀ XUẤT |
| `/expert/timeseries` | Chuỗi thời gian và phân bố | Expert | ĐỀ XUẤT |
| `/expert/seasonality` | Mùa vụ và chu kỳ | Expert | ĐỀ XUẤT |
| `/expert/correlation` | Tương quan đa biến | Expert | ĐỀ XUẤT |
| `/expert/spatial` | Không gian và thay đổi | Expert | ĐỀ XUẤT |
| `/expert/validation` | So sánh mô hình – quan trắc | Expert | ĐIỀU KIỆN |
| `/expert/anomalies` | Bất thường | Expert | ĐỀ XUẤT |
| `/expert/standards` | Quy chuẩn và eligibility | Expert | ĐỀ XUẤT mở rộng |
| `/expert/emissions` | Khám phá phát thải | Expert | ĐIỀU KIỆN / dùng dữ liệu có quyền |
| `/expert/saved` | Phân tích đã lưu | Expert | ĐỀ XUẤT |
| `/admin` | Tổng quan điều hành | Leader/Admin | ĐÃ CÓ phần lõi; cần thiết kế lại |
| `/admin/priorities` | Khu vực ưu tiên | Leader/Admin | ĐỀ XUẤT route riêng; hiện nằm trong tab Tỉnh/thành phố của `/admin` |
| `/admin/trends` | Xu hướng và so sánh | Leader/Admin | ĐỀ XUẤT mở rộng |
| `/admin/emissions` | Phát thải | Leader/Admin | ĐÃ CÓ |
| `/admin/reports` | Báo cáo | Leader/Admin | ĐỀ XUẤT |
| `/admin/operations` | Vận hành nguồn dữ liệu | Operator/Admin | ĐỀ XUẤT tách module đã có |
| `/admin/users` | Người dùng và phân quyền | Admin | CHƯA CÓ |

*Bảng trên là đề xuất điều hướng, không phải danh sách route đã triển khai.*

## 4.3. Ma trận quyền ở mức chức năng

Ký hiệu: `X` = xem; `A` = thao tác phân tích; `M` = quản lý; `–` = không có quyền.

| Nhóm chức năng | Khách | Expert | Leader | Operator | System Admin |
|---|:---:|:---:|:---:|:---:|:---:|
| Dashboard Public / bản đồ / lịch sử công khai | X | X | X | X | X |
| Workspace phân tích chuyên sâu | – | A | X/A* | – | X/A* |
| Lưu phiên phân tích cá nhân | – | A | A* | – | A* |
| Dashboard điều hành / ưu tiên | – | – | X | X* | X |
| Phát thải và báo cáo điều hành | – | X* | X | X* | X |
| Chẩn đoán provider / cache / thu thập | – | – | X* | M | M |
| Quản lý tài khoản, vai trò | – | – | – | – | M |
| Đặt quy tắc cảnh báo nội bộ | – | – | M* | M* | M |

`*` = phụ thuộc quyết định phân quyền cuối cùng; **đề xuất** mặc định ít quyền nhất. **Không kiểm tra quyền chỉ bằng ẩn menu**; backend phải thực thi đầy đủ.

## 4.4. Thiết kế menu khuyến nghị

**Public:** Tổng quan · Live · Lịch sử · Tra cứu tỉnh · Hiểu dữ liệu.  
**Expert:** Workspace · Chuỗi thời gian · Mùa vụ · Tương quan · Không gian · Đánh giá dữ liệu · Phân tích đã lưu.  
**Leadership:** Tổng quan · Khu vực ưu tiên · Xu hướng · Phát thải · Báo cáo.  
**Operations:** Tình trạng dữ liệu · Provider · Chất lượng · Nhật ký.  
**System Admin:** Tài khoản · Vai trò · Cấu hình phân quyền.

# 5. ĐẶC TẢ KHU VỰC PUBLIC – NGƯỜI DÙNG THÔNG THƯỜNG

## P01. Tổng quan nhanh chất lượng không khí

- **Trạng thái:** ĐÃ CÓ lõi; ĐỀ XUẤT tái tổ chức giao diện.
- **Mục tiêu:** Người dùng hiểu tình hình chính trong vài giây.
- **Thông tin:** Khu vực đang chọn; AQI/loại AQI; nguồn; thời điểm quan trắc; độ mới; chất ô nhiễm chi phối nếu nguồn cung cấp; đường dẫn xem chi tiết.
- **Tương tác:** Chọn tỉnh, đổi Live/Historical, mở giải thích màu, xem nguồn.
- **Quy tắc:** Nếu chỉ có điểm đại diện, ghi “AQI tại điểm đại diện”, không ghi “AQI trung bình tỉnh”; không biến dữ liệu mô hình thành AQI trạm.
- **Hiển thị lỗi:** “Chưa có dữ liệu gần đây” và mốc hợp lệ gần nhất; không hiển thị AQI bằng 0 để thay thế.
- **Nghiệm thu:** Người dùng biết ngay **giá trị, nơi chốn, thời điểm, nguồn và độ tin cậy** của thông tin.

## P02. Bản đồ Live và tra cứu địa điểm

- **Trạng thái:** ĐÃ CÓ.
- **Dữ liệu:** WAQI (marker trạm), API Ninjas (điểm đại diện tỉnh), độ mới và cờ chất lượng.
- **Tương tác:** Tìm tỉnh/trạm, lọc nguồn/trạng thái, zoom, cluster, chọn tỉnh hoặc marker, xem preview, toàn màn hình; mở lịch sử từ liên kết ở cuối thẻ preview.
- **Hành vi liên kết:** Trạm WAQI mở trang lịch sử trạm; tỉnh mở trang chi tiết lịch sử tỉnh. Liên kết nằm trong thẻ hiện có và thẻ giữ mở khi rê chuột hoặc focus vào nội dung.
- **Nội dung giao diện:** Chỉ trình bày thông tin cần cho người dùng như nguồn, chỉ số, trạng thái và cách đọc dữ liệu. Các quy tắc xử lý, điều kiện lọc/kiểm tra và chi tiết pipeline được giữ trong tài liệu kỹ thuật, không đưa vào preview, popup hoặc panel.
- **Chọn tỉnh:** Panel tỉnh cần danh sách địa điểm đầy đủ để tìm điểm đại diện; danh sách địa điểm đang lọc tiếp tục được dùng riêng cho panel trạm/địa điểm.
- **Nghiệm thu:** Bản đồ và danh sách cùng phản ánh bộ lọc; chọn địa điểm nào thì chi tiết khớp địa điểm đó; liên kết lịch sử mở đúng trạm/tỉnh mà không làm mất thẻ trước khi nhấn.

## P03. Lịch sử cơ bản 7/30 ngày và chi tiết tỉnh

- **Trạng thái:** ĐÃ CÓ.
- **Đề xuất cải thiện:** Mặc định một chỉ số chính; preset 7 ngày/30 ngày/năm; tóm tắt ngắn “so với kỳ trước” **khi các kỳ có thể so sánh**; không nhồi tất cả biến khoa học vào giao diện đầu tiên.
- **Biểu đồ:** Line Chart hiện có, AQI Calendar hiện có, các thẻ pollutant.
- **Nghiệm thu:** Khi thiếu dữ liệu, đoạn xu hướng bị đứt và có giải thích; không tạo kết luận tăng/giảm nếu số mẫu không đạt ngưỡng được công bố.

## P04. So sánh hai địa phương dễ hiểu

- **Trạng thái:** ĐÃ CÓ so sánh cơ bản; ĐỀ XUẤT giao diện riêng đơn giản hơn.
- **Đầu vào:** Tỉnh A/B, chất chỉ số, nguồn, cùng khoảng thời gian, cùng độ phân giải.
- **Đầu ra:** Hai giá trị tổng hợp, mức chênh lệch tuyệt đối, tương đối nếu mẫu số hợp lệ, đồ thị song song và độ phủ của từng địa phương.
- **Quy tắc:** Không so sánh AQI từ hai hệ quy chiếu/phương pháp không tương thích; nếu hai chuỗi có độ phủ khác nhau lớn, hiển thị cảnh báo hoặc vô hiệu hóa kết luận xếp hạng.
- **Nghiệm thu:** Phần chênh lệch đi kèm cùng đơn vị và thời kỳ; không so sánh trộn trung bình tháng với thời điểm tức thời.

## P05. Giải thích AQI, chất ô nhiễm và dữ liệu

- **Trạng thái:** ĐỀ XUẤT.
- **Nội dung:** AQI là gì; nồng độ khác AQI thế nào; PM2.5/PM10/NO₂/SO₂/CO/O₃ là gì; dữ liệu trạm – mô hình – điểm đại diện khác nhau ra sao; ý nghĩa “dữ liệu cũ”, “thiếu”, “ước tính”, “độ phủ”; QCVN khác AQI.
- **UI:** Tooltip tại KPI, trang giải thích, liên kết “Vì sao có sự khác biệt giữa hai nguồn?”.
- **Yêu cầu nội dung:** Khuyến nghị sức khỏe mang tính tham khảo theo khung phân loại được công bố và không mô tả như chẩn đoán y khoa.
- **Nghiệm thu:** Mỗi thuật ngữ quan trọng trên trang chính đều có lời giải thích người phổ thông hiểu được.

## P06. Địa điểm yêu thích và truy cập nhanh

- **Trạng thái:** ĐỀ XUẤT.
- **MVP không đăng nhập:** Lưu 1–5 tỉnh trong local storage của trình duyệt; chỉ lưu mã địa điểm, không lưu dữ liệu nhạy cảm; có nút xóa.
- **Mở rộng có tài khoản:** Đồng bộ yêu thích giữa thiết bị qua hồ sơ riêng trong cơ sở dữ liệu ứng dụng.
- **Nghiệm thu:** Khi mở lại website, danh sách yêu thích còn tồn tại trong cùng trình duyệt; khi xóa dữ liệu trình duyệt thì không bảo đảm giữ lại nếu chưa đăng nhập.

## P07. Bản tin tóm tắt theo ngày/tuần

- **Trạng thái:** ĐỀ XUẤT.
- **Đầu vào:** Tỉnh, chỉ số, thời kỳ 7/30 ngày, nguồn dữ liệu.
- **Đầu ra:** Giá trị thống kê, thay đổi so với kỳ trước, khoảng thiếu dữ liệu và các ngày nổi bật; minh họa bằng mini-trend.
- **Quy tắc:** Đây là **bản tin hồi cứu dữ liệu**, không gọi là dự báo; mọi nhận định phải suy ra được từ chỉ số và điều kiện độ phủ được công bố.
- **Nghiệm thu:** Với dữ liệu không đủ, bản tin hiển thị “Chưa đủ dữ liệu để tổng kết” thay vì một kết luận mặc định.

## P08. Cảnh báo theo ngưỡng cá nhân (mở rộng)

- **Trạng thái:** ĐỀ XUẤT sau giai đoạn lõi.
- **Đầu vào:** Địa điểm, chất/AQI, ngưỡng theo hệ phân loại được chọn, kênh nhận cảnh báo, tần suất tối đa.
- **Hành vi:** Đánh giá trên dữ liệu đủ mới, hợp lệ, có định danh nguồn; chống lặp thông báo; có lịch sử thông báo và quyền tắt.
- **Lưu ý:** Không gửi cảnh báo vượt **QCVN pháp lý** từ dữ liệu chưa đủ điều kiện; có thể gửi cảnh báo mức AQI theo nguồn với nhãn phù hợp.
- **Nghiệm thu:** Cảnh báo có mốc dữ liệu, nguồn và lý do kích hoạt; không gửi từ dữ liệu cũ vượt TTL cấu hình.

## P09. Liên kết chia sẻ có bộ lọc

- **Trạng thái:** Có query string cho một số bộ lọc Live; ĐỀ XUẤT chuẩn hóa toàn bộ.
- **Đầu ra:** URL chứa khu vực, chế độ, chỉ số, nguồn và khoảng thời gian (không chứa access token).
- **Yêu cầu:** Mở trên thiết bị khác tái tạo được cùng phạm vi; chỉ hiện dữ liệu người nhận có quyền xem.

## P10. Trang nguồn, phương pháp và độ tin cậy

- **Trạng thái:** ĐÃ CÓ một số metadata; ĐỀ XUẤT gom thành trang dễ tiếp cận.
- **Nội dung:** Nguồn WAQI/API Ninjas/CAMS, phạm vi thời gian, định nghĩa chỉ số, cập nhật gần nhất, cách tổng hợp cấp tỉnh, chú giải nguồn trạm và mô hình, các giới hạn QCVN.
- **Nghiệm thu:** Người dùng không thể nhầm trung bình tỉnh với điểm đại diện sau khi đọc thông tin nguồn.

## P11. Thiết kế mobile và khả năng tiếp cận

- **Trạng thái:** Cần kiểm thử thực tế; không giả định hiện có/không có.
- **Đề xuất:** Ưu tiên layout dọc, bảng cuộn ngang hợp lý, filter drawer, chú giải bằng chữ/biểu tượng ngoài màu sắc, điều hướng bàn phím, nhãn cho biểu đồ và bản đồ, thay thế dạng bảng cho biểu đồ.

## P12. Thông báo trạng thái dữ liệu

- **Trạng thái:** ĐÃ CÓ lỗi/rỗng/độ mới ở nhiều nơi; ĐỀ XUẤT chuẩn hóa.
- **Các trạng thái:** Đang tải; có dữ liệu mới; có dữ liệu cũ; một phần; thiếu; không hợp lệ; chưa công bố; lỗi kết nối; không đủ điều kiện tính chỉ số.
- **Quy tắc:** `Không có dữ liệu` ≠ `Chất lượng không khí tốt` và `Chưa đánh giá được vượt chuẩn` ≠ `Không vượt chuẩn`.

# 6. ĐẶC TẢ KHU VỰC EXPERT – CHUYÊN GIA PHÂN TÍCH

## 6.0. Triết lý xây dựng Expert Analytics Workspace

**Expert không phải trang User được cộng thêm nhiều biểu đồ.** Đây là môi trường cho phép người có chuyên môn:

1. Xác định **câu hỏi phân tích** (trước khi chọn biểu đồ).
2. Lựa chọn dữ liệu phù hợp theo **nguồn, vùng, thời gian, chất, độ phân giải, đơn vị**.
3. Kiểm tra nhanh **độ phủ, chất lượng, khoảng thiếu, loại đại lượng**.
4. Chọn **phương pháp thống kê** và tham số một cách có kiểm soát.
5. Quan sát nhiều biểu diễn dữ liệu và các chỉ số thống kê.
6. Kiểm tra giả định/giới hạn, đối chiếu mẫu nếu cần.
7. Lưu cấu hình, xuất bảng dữ liệu và hình; tái tạo phân tích.

### Bộ lọc chung Expert (áp dụng xuyên module)

| Nhóm tham số | Tùy chọn đề xuất | Quy tắc |
|---|---|---|
| Nguồn | CAMS, WAQI history, API Ninjas history nếu có | Chỉ hiện chuỗi nguồn thực sự được công bố và có quyền truy cập |
| Chất / biến | PM2.5, PM10, PM1, NO₂, SO₂, CO, O₃, AQI; khí tượng; AOD/tổng cột | Chỉ cho phép phép phân tích phù hợp với kiểu đại lượng và đơn vị |
| Địa điểm | 1–N tỉnh, trạm, điểm đại diện hoặc nhóm tỉnh | Không trộn phạm vi “trạm” với “trung bình tỉnh” mà không chú thích |
| Thời gian | Từ–đến, năm, tháng, mùa, khoảng so sánh | Hiển thị timezone, khả năng năm nhuận, kỳ đủ/thiếu |
| Độ phân giải | Giờ, 3 giờ, ngày, tháng, năm khi dữ liệu hỗ trợ | Không tạo độ phân giải giả cao hơn quan trắc gốc |
| Phép tổng hợp | Mean, median, min/max, P90/P95, sum (nếu hợp nghĩa) | Chỉ số “sum” không dùng tùy tiện cho nồng độ |
| Độ phủ tối thiểu | Ngưỡng cấu hình của phân tích | Hiển thị số mẫu hợp lệ/kỳ vọng, không che ngưỡng |
| Quy tắc giá trị thiếu | Loại mẫu thiếu, đánh dấu gap; nội suy chỉ khi chủ động chọn và được phép | Mặc định **không tự nội suy** dữ liệu phân tích để làm đẹp đường |
| Lưu cấu hình | Tên, ghi chú, phiên bản tham số | Không chứa token hoặc dữ liệu nhạy cảm trong URL |

### Mẫu cấu trúc màn hình Expert

```text
+-------------------------------------------------------------+
| Expert Analytics                                             |
| Câu hỏi phân tích / Module       [Lưu] [Xuất] [Trợ giúp]     |
+----------------------+--------------------------------------+
| BỘ LỌC / THAM SỐ     |  KPI ĐỘ PHỦ + CHẤT LƯỢNG DỮ LIỆU    |
| - Nguồn              +--------------------------------------+
| - Chất               |                                      |
| - Địa điểm           |     BIỂU ĐỒ PHÂN TÍCH CHÍNH         |
| - Thời gian          |                                      |
| - Độ phân giải       +--------------------------------------+
| - Phương pháp        |  Biểu đồ phụ / phân bố / so sánh     |
| - Ngưỡng chất lượng  +--------------------------------------+
| [Phân tích] [Đặt lại]|  Bảng kết quả, metadata, ghi chú     |
+----------------------+--------------------------------------+
```

**Quy tắc UX:** Bộ lọc được áp dụng nhất quán cho KPI, biểu đồ và bảng. Khi tham số thay đổi nhưng người dùng chưa bấm “Phân tích”, cần phân biệt rõ cấu hình đang chỉnh với kết quả hiện đang hiển thị, tránh hiểu nhầm.

## E01. Trình tạo phiên phân tích (Analysis Workspace)

- **Trạng thái:** ĐỀ XUẤT; sử dụng lại dữ liệu và chart hiện có.
- **Vai trò:** Trung tâm điều hướng của Expert.
- **Bài toán:** Một chuyên gia muốn tạo bộ phân tích về PM2.5 miền Bắc giai đoạn 2015–2025, với 5 tỉnh, nguồn CAMS và độ phân giải tháng.
- **Đầu vào:** Tên phân tích; chủ đề; danh sách tỉnh; chỉ số; nguồn; kỳ; cadence; bộ lọc chất lượng.
- **Đầu ra:** Trang kết quả có KPI độ phủ, những module đủ điều kiện chạy và liên kết tới từng biểu đồ.
- **Tương tác:** Tạo mới, đổi tên, sao chép cấu hình, lưu, mở lại, xóa phiên cá nhân, chia sẻ link cấu hình không chứa bí mật.
- **Quy tắc:** Không bắt người dùng lưu phiên trước mới được phân tích; lưu là tiện ích bổ sung.
- **Điều kiện nghiệm thu:** Một cấu hình được lưu có thể mở lại với cùng bộ lọc, phép tính và mô tả; nếu dữ liệu nền đã được cập nhật, phải phân biệt **kết quả tái tính** với **snapshot kết quả đã lưu**.
- **Ưu tiên:** P1 sau xác thực và bộ lọc chung; lưu cấu hình có thể triển khai P2.

## E02. Phân tích chuỗi thời gian đa địa điểm / đa chỉ số

- **Trạng thái:** ĐÃ CÓ đường xu hướng đơn, so sánh tỉnh/năm cơ bản; ĐỀ XUẤT multi-series nâng cao.
- **Câu hỏi:** PM2.5 tại 3–5 tỉnh thay đổi ra sao trong cùng giai đoạn? O₃ và NO₂ có diễn biến khác nhau không?
- **Đầu vào:** 1–8 chuỗi tùy giới hạn UI/performance; nguồn tương thích; chỉ số; độ phân giải; kỳ; cách chuẩn hóa nếu cần.
- **Biểu đồ:** Multi-line Chart; Small Multiples; tùy chọn đường trung bình trượt; có thể so hai kỳ bằng trục thời gian tương đối.
- **KPI:** Giá trị trung bình, min/max, n hợp lệ, % phủ, thay đổi đầu–cuối kỳ nếu số mẫu đủ và định nghĩa có nghĩa.
- **Tương tác:** Chọn/bỏ chuỗi; hover đồng bộ; zoom; chọn khoảng; bật/tắt mean/median/rolling; CSV và SVG.
- **Không nên:** Vẽ hai đại lượng khác đơn vị trên chung trục Y mà không chú giải rõ. Khuyến nghị small multiples hoặc chuẩn hóa z-score nếu chỉ so hình dạng (gắn nhãn rõ ràng).
- **Thiếu dữ liệu:** Đường đứt; series không hợp lệ được liệt kê riêng; không kéo đường qua khoảng thiếu lớn bằng mặc định.
- **Nghiệm thu:** Tooltip hiển thị timestamp, timezone, tỉnh, nguồn, đại lượng, đơn vị và chất lượng; xuất CSV giữ cả khoảng thiếu.
- **Ưu tiên:** P1.

## E03. Thống kê mô tả và phân bố dữ liệu

- **Trạng thái:** Hiện mới có mean/min/max và thống kê mẫu rải rác; ĐỀ XUẤT bảng thống kê và phân phối.
- **Câu hỏi:** Hai tỉnh cùng trung bình PM2.5 nhưng nơi nào biến động lớn hơn? Phân bố có bị lệch bởi một số đợt cực trị không?
- **Đầu vào:** Dữ liệu theo tỉnh/chất/kỳ; mức độ phân giải; min sample và độ phủ.
- **Chỉ số:** n hợp lệ, n kỳ vọng, coverage, mean, median, standard deviation, P25, P75, P90, P95, min, max, IQR; số lượng giá trị thiếu/không hợp lệ.
- **Biểu đồ:** Histogram; Box Plot; Violin Plot (tùy chọn); ECDF; bảng thống kê.
- **Tương tác:** So sánh nhóm tỉnh, nhóm năm, mùa; chọn phạm vi trục; hover phần tử và xem số mẫu.
- **Giới hạn:** Violin/KDE dễ gây ảo giác khi mẫu ít; không hiển thị đường mật độ nếu n quá thấp; không xếp hạng bằng giá trị cực trị đơn lẻ.
- **Nghiệm thu:** Tất cả chỉ số tính trên tập quan sát sau lọc và dùng định nghĩa phân vị thống nhất giữa backend/frontend; biểu đồ có ghi n.
- **Ưu tiên:** P1.

## E04. Phân tích xu hướng dài hạn

- **Trạng thái:** ĐÃ CÓ trend cơ bản, so sánh năm; ĐỀ XUẤT phân tích xu hướng nhiều năm.
- **Câu hỏi:** Trung bình PM2.5 10 năm qua tăng/giảm đều hay chịu tác động bởi vài thời kỳ đặc biệt?
- **Đầu vào:** Khu vực, pollutant, nguồn, năm bắt đầu–kết thúc, cadence tháng/năm, điều kiện độ phủ.
- **Đầu ra:** Series năm, thay đổi tuyệt đối/tỷ lệ, xu hướng trung bình trượt, bảng từng năm và chất lượng tương ứng.
- **Biểu đồ:** Line + Rolling Average; Year-over-Year bar; có thể bổ sung linear trend với khoảng bất định nếu phương pháp đủ chặt.
- **Phương pháp:** Không tùy tiện suy ra xu hướng dài hạn từ vài điểm; khi dùng hồi quy cần nêu mô hình, giả định, n và độ phù hợp. Với chuỗi có mùa vụ và tự tương quan, phương pháp phải xét ảnh hưởng này nếu muốn suy luận thống kê.
- **Nghiệm thu:** Người dùng có thể bỏ năm thiếu/không đủ phủ; bảng kết quả ghi cụ thể những năm bị loại; không tự nhận là “cải thiện do chính sách”.
- **Ưu tiên:** P1.

## E05. Phân tích tính mùa vụ theo tháng và mùa

- **Trạng thái:** ĐÃ CÓ lịch AQI; ĐỀ XUẤT phân tích chu kỳ định lượng.
- **Câu hỏi:** Tháng nào PM2.5 thường cao? Có sự khác biệt lặp lại giữa mùa khô/mưa hoặc các mùa do người dùng định nghĩa không?
- **Đầu vào:** Chất, tỉnh, nguồn, nhiều năm; cách xác định mùa; aggregation; tiêu chí chất lượng.
- **Đầu ra:** Thống kê mean/median/P90 của từng tháng, số năm góp dữ liệu, phần trăm độ phủ tháng, so sánh theo mùa.
- **Biểu đồ:** Year–Month Heatmap (hàng = năm, cột = tháng); Monthly Box Plot; Seasonal Multi-year Line Chart; Small Multiples theo tỉnh.
- **Quy tắc:** “Mùa” có thể khác nhau theo vùng; cho phép cấu hình tháng thuộc mùa, không gán mùa đồng nhất cho cả Việt Nam mà không giải thích.
- **Nghiệm thu:** Mỗi ô heatmap có giá trị, đơn vị, số mẫu và coverage; ô thiếu phải hiển thị màu trung tính, không bị diễn giải là ô nhiễm thấp.
- **Ưu tiên:** P1 (đặc biệt phù hợp lịch sử dài).

## E06. Phân tích theo giờ trong ngày và ngày trong tuần

- **Trạng thái:** ĐỀ XUẤT.
- **Câu hỏi:** Nồng độ thay đổi thế nào theo giờ địa phương? Có khác biệt giữa ngày làm việc và cuối tuần?
- **Dữ liệu cần:** Chuỗi theo giờ/3 giờ với timestamp chuẩn và đủ nhiều ngày; tùy nguồn có thể không phù hợp để suy diễn về giao thông đô thị.
- **Đầu ra:** Median/mean theo giờ, P25–P75, số mẫu đóng góp, tần suất ngày có dữ liệu.
- **Biểu đồ:** Hour-of-Day Heatmap (giờ × ngày/tháng); 24-hour profile; Box Plot theo khung giờ.
- **Lưu ý:** Ghi timezone Việt Nam; với dữ liệu 3 giờ chỉ xuất hiện các mốc giờ có sẵn, không tự tạo 24 giá trị mỗi ngày.
- **Nghiệm thu:** Không cho chọn “theo từng giờ” nếu nguồn gốc chỉ cung cấp cadence 3 giờ và không có phương pháp xử lý được chấp thuận.
- **Ưu tiên:** P2.

## E07. Tương quan giữa các chất ô nhiễm

- **Trạng thái:** ĐỀ XUẤT.
- **Câu hỏi:** PM2.5 và PM10 biến động cùng nhau như thế nào? NO₂ và O₃ có mối quan hệ đồng biến/nghịch biến trong tập dữ liệu chọn không?
- **Đầu vào:** Hai hoặc nhiều biến tương thích, cùng vị trí, cùng thời điểm/cadence, quy tắc làm sạch, ngưỡng số cặp hợp lệ.
- **Chỉ số:** Pearson `r`; Spearman `ρ`; số cặp quan sát `n`; tùy chọn phân tầng theo mùa.
- **Biểu đồ:** Scatter Plot có điểm; ma trận tương quan (Correlation Matrix); scatterplot matrix giới hạn biến để tránh quá tải.
- **Quy tắc:** Chỉ tính trên cặp đã được đồng bộ; không ghép đại một dữ liệu ngày với dữ liệu giờ; không tuyên bố quan hệ nhân quả; tránh màu biểu diễn mức ý nghĩa không được tính.
- **Nghiệm thu:** Có thể bấm một ô ma trận để mở scatter của hai biến, xem n, r/ρ và phạm vi mẫu hợp lệ; thông báo nếu chuỗi hằng số hoặc n quá nhỏ.
- **Ưu tiên:** P1.

## E08. Tương quan ô nhiễm – khí tượng

- **Trạng thái:** Có các biến khí tượng ở Historical/Province; ĐỀ XUẤT phân tích đa biến.
- **Câu hỏi:** PM2.5 liên hệ với nhiệt độ, độ ẩm, áp suất ra sao? Điều kiện gió nào thường đi kèm mức nồng độ cao?
- **Đầu vào:** Chất ô nhiễm, biến khí tượng, vùng, kỳ, cadence, phương án ghép dữ liệu đồng thời, bộ lọc chất lượng.
- **Chỉ số:** Pearson/Spearman, phân nhóm theo mùa, số mẫu hợp lệ, có thể thống kê theo từng dải nhiệt/độ ẩm.
- **Biểu đồ:** Scatter Plot + đường fit tùy chọn; Heatmap tương quan; binned scatter; Wind Rose / Pollution Rose khi có vector gió phù hợp.
- **Điều kiện đặc biệt:** Nếu dùng hai thành phần gió u/v phải tính hướng/tốc độ theo quy ước meteorological được ghi rõ; không suy hướng trực tiếp từ nhãn u hoặc v.
- **Giới hạn:** Tương quan đơn biến có thể bị mùa vụ, địa hình, vùng và tự tương quan thời gian chi phối; nên cho xem phân tầng theo mùa và giải thích giới hạn.
- **Nghiệm thu:** UI nêu rõ bộ cặp tương ứng, đơn vị của từng trục, phương pháp tính và câu lưu ý “tương quan không chứng minh quan hệ nhân quả”.
- **Ưu tiên:** P1.

## E09. Phân tích độ trễ (lag analysis) giữa các chuỗi

- **Trạng thái:** ĐỀ XUẤT nâng cao.
- **Câu hỏi:** Một biến khí tượng có liên hệ thống kê với biến động ô nhiễm tại độ trễ 3 giờ/1 ngày hay không?
- **Đầu vào:** Hai chuỗi đã đồng bộ, dải lag hợp lý, cadence ổn định, quy tắc giữ khoảng thiếu.
- **Đầu ra:** Hệ số tương quan theo lag, số cặp thực ở từng lag; biểu đồ lag–correlation.
- **Giới hạn:** Các chuỗi có mùa vụ/tự tương quan dễ tạo tương quan giả; đây là công cụ khám phá, không suy ra quan hệ nhân quả hoặc nguồn phát thải.
- **Nghiệm thu:** Mỗi lag hiển thị n tương ứng; nếu số cặp ít, dấu `không đủ dữ liệu` thay cho hệ số.
- **Ưu tiên:** P3 / nghiên cứu nâng cao.

## E10. Phân tích không gian nâng cao

- **Trạng thái:** ĐÃ CÓ bản đồ tỉnh, chọn tỉnh và Top 5; ĐỀ XUẤT so sánh không gian nhiều giai đoạn.
- **Câu hỏi:** Vùng nào cao ổn định trong nhiều năm? Vùng nào thay đổi mạnh nhất giữa 2 kỳ?
- **Đầu vào:** Chất, nguồn, phép tổng hợp, kỳ A, kỳ B, danh sách tỉnh, điều kiện phủ tối thiểu.
- **Đầu ra:** Giá trị A, B, delta tuyệt đối, delta %, cờ đủ điều kiện so sánh, bảng xếp hạng có giải thích.
- **Biểu đồ:** Difference Choropleth; side-by-side maps; bản đồ mean/median theo kỳ; chart xếp hạng theo delta; boxplot theo vùng.
- **Giới hạn:** Khi bản đồ dùng sản phẩm mô hình, mọi giá trị cấp tỉnh là kết quả đại diện/tổng hợp từ lưới theo phương pháp hệ thống, không phải tất cả tỉnh đều có trạm đo. Biên giới hành chính khác grid mô hình; cần diễn giải phương pháp gán tỉnh.
- **Nghiệm thu:** Có chú giải màu đối xứng quanh 0 với bản đồ chênh lệch, có dấu thiếu/không đủ coverage và bảng số tương ứng.
- **Ưu tiên:** P1–P2.

## E11. Đánh giá mô hình CAMS với dữ liệu quan trắc/provider

- **Trạng thái:** ĐỀ XUẤT, **ĐIỀU KIỆN cao**.
- **Câu hỏi:** Dữ liệu mô hình sai khác bao nhiêu so với quan trắc có thể so sánh tại các trạm?
- **Đầu vào:** Một đại lượng vật lý cùng đơn vị (ví dụ nồng độ PM2.5 nếu cả hai bên có nồng độ đã kiểm chứng); trạm với tọa độ đáng tin; thời gian giao nhau; matching rule; mô hình ứng với vị trí/thời điểm; chất lượng quan trắc.
- **Đầu ra:** Bảng các cặp `t_model`, `t_observed`, `value_model`, `value_observed`, sai số, n cặp, Bias, MAE, RMSE, correlation, độ phủ của các cặp.
- **Biểu đồ:** Observed vs Model Scatter (đường 1:1), hai đường thời gian, residual histogram, residual theo thời điểm.
- **Cần thiết kế trước:** Ghép theo khoảng thời gian cho phép; cách lấy giá trị grid tại trạm; xử lý độ cao, loại đại lượng, thiếu dữ liệu; loại bỏ bản ghi AQI nguồn khi không có phép chuyển hợp lệ sang nồng độ cùng kỳ.
- **Không được:** Lấy AQI và nồng độ cùng một “chất” làm hai giá trị tương đương; coi điểm đại diện tỉnh là đo tại trạm; áp công thức AQI một cách tùy tiện.
- **Nghiệm thu:** Chỉ bật nút “Tính sai số” nếu có cặp cùng đại lượng/đơn vị và mapping hợp lệ; nếu không, giải thích lý do không đủ điều kiện.
- **Ưu tiên:** P3, sau kiểm kê và kiểm chứng dữ liệu trạm.

## E12. Phát hiện bất thường (Anomaly Analysis)

- **Trạng thái:** ĐỀ XUẤT.
- **Câu hỏi:** Có giai đoạn nào PM2.5 cao bất thường so với phân bố lịch sử của chính tỉnh trong cùng mùa?
- **MVP phương pháp:** Tính baseline theo tháng/mùa; anomaly score = giá trị hiện tại trừ median lịch sử cùng nhóm; có thể chuẩn hóa bằng MAD hoặc độ lệch chuẩn khi đủ mẫu.
- **Tham số:** Tỉnh, chất, nguồn, baseline years, giai đoạn phát hiện, ngưỡng score, điều kiện n và coverage.
- **Biểu đồ:** Series có đánh dấu bất thường, bảng event, calendar heatmap, phân bố điểm bất thường.
- **Giới hạn:** Anomaly là bất thường thống kê, **không tự động là sự cố môi trường, vượt chuẩn hay nguyên nhân cụ thể**. Tránh baseline quá ngắn; không suy diễn từ một điểm dữ liệu lỗi.
- **Nghiệm thu:** Mỗi event có ngày/giờ, giá trị, baseline, phương pháp, score và chất lượng; có nút xem chuỗi gốc.
- **Ưu tiên:** P2.

## E13. Phân tích QCVN và chuẩn tham chiếu

- **Trạng thái:** ĐÃ CÓ workspace `exceedances` kiểm tra eligibility; phần kết luận đang GIỚI HẠN.
- **Câu hỏi:** Tập dữ liệu nào đủ điều kiện tính kỳ trung bình? Nếu hợp lệ, cửa sổ nào vượt mức giới hạn áp dụng?
- **Đầu vào:** Chất, tiêu chuẩn/phiên bản, loại kỳ trung bình (1h/8h/24h/năm tùy tiêu chuẩn và chất), nguồn, tỉnh/trạm, khoảng thời gian, chính sách áp dụng.
- **Kết quả mức 1 (luôn có thể làm):** Tỷ lệ candidate đủ điều kiện, số lượng theo lý do loại, số nguồn hợp lệ, bảng giải thích và các mốc chưa thể đánh giá.
- **Kết quả mức 2 (chỉ khi đủ điều kiện):** Nồng độ đã được xác nhận, đường giới hạn, số cửa sổ vượt, tỷ lệ vượt, thời lượng/số ngày và bản đồ theo địa điểm đủ điều kiện.
- **Biểu đồ:** Eligibility Funnel, lý do loại, nồng độ theo thời gian + threshold, Calendar trạng thái hợp lệ/vượt/không vượt, bảng sự kiện.
- **Quy tắc:** Không dùng từ “vi phạm pháp luật” thay cho “giá trị vượt ngưỡng tham chiếu” nếu không đáp ứng đầy đủ các điều kiện pháp lý, phương pháp và loại nguồn.
- **Khi dữ liệu chưa đủ:** Hiển thị `Chưa xác định` và cụ thể “thiếu thông tin đại lượng/đơn vị/kỳ trung bình/độ phủ ...”; không tô xanh như là “đạt chuẩn”.
- **Nghiệm thu:** Mọi kết quả vượt ngưỡng truy vết được chuỗi đầu vào, chuẩn, giới hạn và cách tính kỳ trung bình; kết quả `null` không được ép thành 0.
- **Ưu tiên:** P1 để hoàn thiện diagnostics, P3 để tính vượt khi dữ liệu đủ.

## E14. Phân tích phát thải cho chuyên gia

- **Trạng thái:** Có trang Admin Emissions; ĐỀ XUẤT tái sử dụng ở Expert với quyền thích hợp.
- **Câu hỏi:** Ngành nào phát thải lớn? Biến động theo năm? Các nguồn cụ thể và vùng tổng hợp phân bố ra sao?
- **Đầu vào:** Chất phát thải, kỳ, ngành, phân ngành, loại nguồn, mã nguồn, miền địa lý nếu mapping xác nhận.
- **Đầu ra:** Chuỗi tổng phát thải quốc gia, bảng ngành/phân ngành, nguồn điểm/vùng tổng hợp, chênh lệch năm trước.
- **Mở rộng:** Overlay với chuỗi nồng độ chỉ để *khám phá đồng biến động* sau khi chuẩn hóa thời gian/địa lý, không tự suy ra nguồn gây ô nhiễm.
- **Biểu đồ:** Trend Column, Sector Bar, Sankey/Treemap có điều kiện, source map nếu tọa độ được xác minh, scatter khám phá giữa tổng phát thải và chất ô nhiễm.
- **Giới hạn dữ liệu:** Đơn vị Climate TRACE hiện chưa xác minh trong bản kiểm kê; **không gán tấn hoặc CO₂e** trước khi xác minh. Tổng quốc gia, ngành, phân ngành là cấp tổng hợp riêng, không cộng chồng sai.
- **Nghiệm thu:** Khi đơn vị chưa rõ, API/UI giữ nhãn “giá trị theo nguồn” và vô hiệu hóa phép so sánh không cùng đại lượng.
- **Ưu tiên:** P2 cho các phân tích hiện sẵn; P3 cho bản đồ/overlay.

## E15. Khảo sát chất lượng và khả dụng của dữ liệu

- **Trạng thái:** ĐÃ CÓ thống kê chất lượng trong Admin; ĐỀ XUẤT màn hình tự phục vụ cho Expert.
- **Mục tiêu:** Expert biết dữ liệu nào có thể dùng trước khi chạy thống kê.
- **Thông tin:** Nguồn, chỉ số, vùng, khoảng công bố, cadence, timezone, đơn vị, sample count, expected count, valid ratio, missing ratio, kỳ bị khuyết, thời điểm cập nhật, phiên bản phương pháp.
- **Biểu đồ:** Availability Matrix (source × metric), coverage heatmap theo tỉnh/tháng, gap timeline, bar thành phần valid/missing/invalid.
- **Tương tác:** Chọn module phân tích từ dòng phù hợp; tải danh sách gaps; lọc nguồn đạt min coverage.
- **Nghiệm thu:** Nguồn không có metadata không được biểu diễn như “có đầy đủ”; số mẫu kỳ vọng tương ứng lịch/cadence thực tế.
- **Ưu tiên:** P1 (đòn bẩy lớn, giảm hiểu sai tất cả các phân tích khác).

## E16. Xuất dữ liệu, biểu đồ và báo cáo nghiên cứu

- **Trạng thái:** ĐÃ CÓ CSV/SVG ở nhiều biểu đồ; ĐỀ XUẤT workflow xuất có metadata.
- **Tùy chọn xuất:** CSV đã lọc, CSV số liệu tổng hợp, SVG/PNG biểu đồ, bảng phương pháp, báo cáo PDF/HTML (tùy phạm vi).
- **Thông tin đính kèm:** Tên chỉ số; đơn vị; nguồn; vị trí; thời gian; timezone; cadence; aggregation; quality filters; missing policy; thời điểm tạo; phiên bản phương pháp; nguồn trích dẫn.
- **Quy tắc:** Phân biệt dữ liệu gốc/đã tổng hợp/đã biến đổi; file tên có timestamp và chỉ số; báo số dòng trước khi tải nếu quá lớn.
- **Nghiệm thu:** Một người khác đọc file có thể xác định dữ liệu được tạo từ đâu và theo phương pháp nào; xuất bảng không âm thầm chỉ xuất trang hiện tại trừ khi nhãn nói rõ.
- **Ưu tiên:** P1 mở rộng metadata; P2 báo cáo tự động.

## E17. Lưu phiên, ghi chú và chia sẻ cấu hình

- **Trạng thái:** ĐỀ XUẤT.
- **Chức năng:** Lưu tên/mô tả/tags, đánh dấu yêu thích, ghi chú tại điểm thời gian hoặc biểu đồ, sao chép phiên, xuất manifest JSON, chia sẻ với người có quyền.
- **Phân quyền:** Mặc định chỉ chủ sở hữu đọc/sửa; chia sẻ theo người/nhóm nếu triển khai; không mở public dữ liệu hoặc báo cáo Expert một cách mặc định.
- **Lưu trữ:** Cơ sở dữ liệu ứng dụng giao dịch cho cấu hình và quyền; không lưu credentials trong phân tích.
- **Nghiệm thu:** Xóa phiên không xóa dữ liệu khoa học gốc; chủ sở hữu có thể thu hồi link chia sẻ.
- **Ưu tiên:** P2.

## E18. Từ điển phương pháp / kiểm tra tính tương thích

- **Trạng thái:** ĐỀ XUẤT.
- **Mục tiêu:** Ngăn người dùng Expert tạo biểu đồ khoa học sai dù UI vẫn “chạy được”.
- **Quy tắc tương thích:**
  - AQI chỉ so với AQI nếu chung hệ phân loại/phương pháp, cùng khoảng thời gian có nghĩa.
  - Nồng độ các chất chỉ so khi cùng đại lượng, đơn vị tương thích và cùng kỳ tổng hợp.
  - Tổng cột/AOD không được xem như nồng độ không khí bề mặt.
  - Trạm điểm, điểm đại diện và grid mô hình là các hỗ trợ không gian khác nhau.
  - Chất phát thải và nồng độ xung quanh không cùng đại lượng; chỉ có thể khảo sát quan hệ khi phương pháp cho phép.
- **Hiển thị:** Khi chọn hai chuỗi không tương thích, giải thích cụ thể “đơn vị/không gian/kỳ thời gian không phù hợp”, có gợi ý bộ lọc hợp lệ.
- **Nghiệm thu:** Không thể xuất một kết quả được gắn nhãn sai vì UI đã hợp nhất hai biến không thể so sánh.
- **Ưu tiên:** P1 (đây là yêu cầu an toàn dữ liệu, không phải tiện ích phụ).

## 6.1. Năm kịch bản Expert mẫu

### Kịch bản EX-U01: Mùa vụ PM2.5 trong 10 năm

1. Chọn `/expert/seasonality`, nguồn CAMS, PM2.5, một tỉnh, kỳ nhiều năm.
2. Kiểm tra coverage theo từng năm/tháng; bỏ tháng không đủ mẫu hoặc giữ dưới nhãn thiếu.
3. Xem Year–Month Heatmap và Box Plot theo tháng.
4. Xác định tháng có median cao, tháng có biến động lớn; ghi rõ số năm/mẫu đóng góp.
5. Xuất hình SVG và bảng thống kê CSV kèm metadata.
6. **Không kết luận nguyên nhân** chỉ từ biểu đồ mùa vụ.

### Kịch bản EX-U02: So sánh 5 tỉnh cùng một năm

1. Chọn 5 tỉnh, cùng chất, cùng nguồn, cùng năm và cadence tháng.
2. Multi-line cho diễn biến; Box Plot cho phân bố; bảng mean/median/P90/coverage.
3. Điều chỉnh coverage threshold; quan sát tỉnh bị loại khỏi xếp hạng vì thiếu mẫu.
4. Xuất bảng và lưu cấu hình.

### Kịch bản EX-U03: PM2.5 và nhiệt độ

1. Chọn cùng tỉnh, cùng nguồn/kỳ, cùng thời điểm.
2. Tính các cặp hợp lệ theo quy tắc rõ ràng.
3. Xem Scatter Plot, Pearson, Spearman; phân tầng theo tháng nếu phù hợp.
4. Ghi rõ n và giới hạn diễn giải; không khẳng định nhiệt độ là nguyên nhân gây tăng PM2.5.

### Kịch bản EX-U04: Khác biệt giữa hai giai đoạn

1. Chọn kỳ A, kỳ B, cùng chất và cùng nguồn.
2. Hiển thị hai bản đồ và Difference Map.
3. Xem bảng tỉnh với delta và độ phủ hai kỳ.
4. Lọc chỉ tỉnh có số liệu đủ trong **cả hai** kỳ; lưu kết quả.

### Kịch bản EX-U05: Đối chiếu CAMS và một trạm có dữ liệu quan trắc

1. Chọn trạm được xác minh tọa độ và chuỗi nồng độ tương thích.
2. Kiểm tra thời kỳ giao nhau, phương pháp ghép grid/trạm, cadence và đơn vị.
3. Chỉ khi đủ điều kiện: tạo cặp, hiển thị RMSE/MAE/Bias và scatter 1:1.
4. Nếu không có đủ cặp: dừng phép tính, hiển thị danh sách điều kiện chưa đạt.

# 7. ĐẶC TẢ KHU VỰC ADMIN / LEADERSHIP

## 7.0. Định hướng

Admin hiện tại đã có nhiều KPI và tính năng chẩn đoán kỹ thuật. Khi nâng cấp, nên tổ chức theo hai nhóm:

- **Leadership Dashboard:** tình hình, biến động, ưu tiên, phát thải, báo cáo, chất lượng chứng cứ.
- **Operations Console:** nguồn dữ liệu, độ mới, độ phủ, lỗi và cảnh báo hệ thống; quản lý người dùng tách riêng.

Không nên đưa toàn bộ cron/cache/provider kỹ thuật lên khu vực đầu trang dành cho lãnh đạo. Những thông số đó phục vụ vận hành, không trả lời trực tiếp câu hỏi chính sách.

## A01. Dashboard điều hành tổng quan

- **Trạng thái:** ĐÃ CÓ KPI, Top 5, bản đồ, trend; ĐỀ XUẤT tái cấu trúc.
- **Câu hỏi:** Tình hình tháng/quý/năm ra sao? Vùng nào đáng chú ý? Dữ liệu đáng tin đến mức nào?
- **Thành phần:** Bộ lọc kỳ / chất / nguồn; KPI giá trị tổng hợp, tỉnh cao nhất, độ phủ, thay đổi cùng kỳ, số tỉnh có dữ liệu; bản đồ; trend quốc gia hoặc nhóm tỉnh; bảng 5–10 vùng đáng quan tâm.
- **Bổ sung:** Tóm tắt các thay đổi lớn, ghi rõ định nghĩa mức “cao” hoặc “đáng chú ý”; một thẻ “Chất lượng chứng cứ” thay cho quá nhiều thuật ngữ kỹ thuật.
- **Nghiệm thu:** Tất cả KPI cùng kỳ/phạm vi/cách tổng hợp; lãnh đạo có thể truy ngược từ KPI tới bảng tỉnh và phương pháp.
- **Ưu tiên:** P1.

## A02. Bảng xếp hạng khu vực ưu tiên (Priority Areas)

- **Trạng thái 08/11/2026:** Đã có UI và `GET /api/admin/priorities?year=...`, quyền admin. API tổng hợp `mart_air_quality_hourly` theo timeline/snapshot đã công bố; chưa kiểm thử SQL với Trino/publication thực tế, chưa xác nhận dữ liệu năm 2025. Bộ lọc năm độc lập Historical.
- **Phương pháp hiện hành:** Trung bình số học của các mẫu PM2.5 CAMS hợp lệ, cadence cố định 1 giờ hoặc 3 giờ, năm lịch Việt Nam; sắp xếp theo giá trị gốc giảm dần, đồng hạng kiểu 1–1–3. So sánh năm trước chỉ khi cùng chuỗi, cadence, nguồn và compatibility lane.
- **WHO 2021:** ≤5 AQG; >5–10 IT-4; >10–15 IT-3; >15–25 IT-2; >25–35 IT-1; >35 cao hơn IT-1 (µg/m³). Đây là mức nồng độ tham chiếu, không phải mức rủi ro sức khỏe hay kết luận pháp lý.
- **Điều kiện:** Năm hoàn chỉnh, 100% số mẫu gốc kỳ vọng, không trùng/sai mốc, hợp đồng nguồn/đơn vị/không gian tương thích. Mức 100% là chính sách đầy đủ dữ liệu thận trọng của sản phẩm, không phải ngưỡng WHO. Tỉnh thiếu mẫu được tách ra, có thể hiển thị trung bình mẫu sơ bộ và lý do; không xếp hạng, không gán 0.
- **Giao diện:** Năm, tìm kiếm, lọc WHO, Top 5/10/tất cả, sắp xếp, chi tiết tỉnh, CSV và metadata. Chưa có bản đồ WHO, báo cáo PDF hoặc kiểm thử trình duyệt/integration hoàn chỉnh.
- **Không sử dụng:** Priority Score, trọng số tự đặt, phát thải, ngày vượt QCVN hoặc kết luận nhân quả.
- **Việc còn lại:** Kiểm thử thực tế các năm công bố, tính đúng cadence và publication, kiểm tra hiệu năng và điều kiện dữ liệu; chỉ bổ sung bản đồ khi kết quả thực tế được xác nhận.

## A03. Theo dõi biến động theo kỳ và theo địa phương

- **Trạng thái:** ĐÃ CÓ so sánh năm trước và trend cơ bản; ĐỀ XUẤT nâng cao.
- **Đầu vào:** Kỳ nền, kỳ hiện tại, chỉ số, nguồn, nhóm tỉnh, điều kiện so sánh.
- **Đầu ra:** Đổi tuyệt đối, đổi %, số tỉnh cải thiện/tăng, danh sách thay đổi lớn nhất, độ phủ hai kỳ, bản đồ delta.
- **Biểu đồ:** Year-over-Year, slope chart, difference map, ranking delta.
- **Giới hạn:** Không dùng ngôn ngữ “chính sách X có hiệu quả” nếu không có thiết kế đánh giá chính sách và kiểm soát yếu tố gây nhiễu.
- **Nghiệm thu:** Không tính % tăng khi kỳ gốc bằng 0; không gộp năm có dữ liệu thiếu quá khác biệt mà không ghi cảnh báo.
- **Ưu tiên:** P1.

## A04. Phát thải tổng quan và ngành trọng điểm

- **Trạng thái:** ĐÃ CÓ trang `/admin/emissions` với xu hướng, ngành/phân ngành, nguồn; GIỚI HẠN đơn vị/địa lý.
- **Đề xuất:** Trình bày xu hướng phát thải theo kỳ, top ngành/phân ngành, thay đổi so với năm trước, nguồn lớn theo dataset; có legend đơn vị theo từng chất và chú giải cấp tổng hợp.
- **Chưa nên:** Bản đồ phát thải tỉnh nếu chưa xác minh đơn vị, tọa độ và mapping; không cộng chồng tổng quốc gia với cấp ngành/phân ngành.
- **Nghiệm thu:** Cột số liệu/phát thải có cùng đơn vị được chứng minh; trường chưa xác minh giữ nhãn trung tính.
- **Ưu tiên:** P1 sửa nhãn và tổ chức; P2/P3 mở rộng spatial.

## A05. Tổng hợp QCVN và mức độ phù hợp dữ liệu

- **Trạng thái:** ĐÃ CÓ tab eligibility; GIỚI HẠN kết luận vượt chuẩn.
- **MVP:** KPI số nguồn/bản ghi đủ điều kiện, tỷ lệ có thể đánh giá, các lỗi phổ biến, phạm vi chưa thể kết luận.
- **Sau khi đủ dữ liệu:** Số cửa sổ vượt theo chất/tỉnh/kỳ, xu hướng theo năm, bảng vùng; công bố chuẩn, kỳ và chất lượng.
- **UI:** Không dùng màu xanh lá cho “không đủ dữ liệu”; có thể hiển thị ba trạng thái riêng **Vượt / Không vượt / Chưa thể đánh giá**.
- **Nghiệm thu:** Số `0` chỉ xuất hiện khi đủ điều kiện đánh giá và thực sự có 0 sự kiện, không phải khi API trả null.
- **Ưu tiên:** P1 cho eligibility, P3 cho kết luận.

## A06. Báo cáo điều hành tháng/quý/năm

- **Trạng thái:** ĐỀ XUẤT.
- **Đầu vào:** Thời kỳ, chất chỉ số, nguồn, tỉnh/vùng, lựa chọn các khối, thông tin người lập.
- **Nội dung đề xuất:** Tổng quan tình hình; KPI chính; thay đổi so cùng kỳ; bản đồ; top vùng; phát thải (khi đủ điều kiện); chất lượng dữ liệu; phương pháp; phần giới hạn/kết luận thận trọng.
- **Đầu ra:** Bản xem trước HTML hoặc PDF; metadata, tên người lập, thời điểm tạo, phiên bản phân tích; tệp hình đính kèm nếu cần.
- **Quy tắc:** Báo cáo phải xác định rõ “dữ liệu công bố đến ngày ...”; tránh diễn đạt kết quả tự động như quyết định/chỉ đạo có hiệu lực.
- **Nghiệm thu:** Tất cả số trên báo cáo tái đối chiếu được với dashboard theo đúng bộ lọc và phiên dữ liệu; phần phương pháp bắt buộc.
- **Ưu tiên:** P2.

## A07. Theo dõi một bộ chỉ tiêu (Monitoring Indicators)

- **Trạng thái:** ĐỀ XUẤT.
- **Ví dụ chỉ tiêu:** Trung bình PM2.5 theo năm; tỷ lệ tỉnh có dữ liệu đủ; số tỉnh có xu hướng tăng; độ phủ của nguồn; tỷ lệ dữ liệu QCVN có thể đánh giá.
- **Đầu ra:** Bảng chỉ tiêu: định nghĩa, vùng, năm nền, mục tiêu theo kế hoạch (nếu có), thực tế, khoảng chênh và độ tin cậy.
- **Giới hạn:** Mục tiêu là **giá trị được người quản lý tự khai báo**, không phải chuẩn pháp lý nếu không có văn bản căn cứ.
- **Nghiệm thu:** Mục tiêu ghi người tạo và thời gian; chỉ số thực tế vẫn được tính từ API dữ liệu, không chỉnh sửa thủ công mà không có dấu vết.
- **Ưu tiên:** P3 tùy yêu cầu đồ án.

## A08. Bản đồ và danh sách nguồn phát thải

- **Trạng thái:** Hiện có bảng nguồn, chưa có bản đồ; ĐỀ XUẤT có điều kiện.
- **Điều kiện:** Xác minh tọa độ của nguồn điểm, loại hình nguồn, đơn vị; tách vùng tổng hợp khỏi điểm đo; xác minh mapping tỉnh.
- **Đầu ra:** Map marker theo nguồn điểm, filter ngành/năm/chất, danh sách nguồn đứng đầu; hover số liệu đúng kỳ.
- **Không nên:** Dùng một marker cho vùng tổng hợp rồi diễn giải như một nhà máy cụ thể; chuyển đổi đơn vị tự suy luận.
- **Nghiệm thu:** Một nguồn điểm có thể click xem mã nguồn, ngành, tọa độ, chất, kỳ và thông tin nguồn; vùng tổng hợp có ký hiệu khác rõ ràng.
- **Ưu tiên:** P3.

## A09. Tóm tắt vấn đề cần quan tâm và giải thích căn cứ

- **Trạng thái:** ĐỀ XUẤT.
- **Chức năng:** Tạo một danh sách “Điểm đáng chú ý trong kỳ” dựa trên quy tắc được công bố (ví dụ tỉnh tăng nhiều nhất, tỉnh có P90 cao nhất, coverage suy giảm mạnh).
- **Đầu ra:** Mỗi insight gồm câu tóm tắt định lượng, bộ lọc, so sánh, minh họa và nút mở phân tích chi tiết.
- **Giới hạn:** Đây là **insight theo quy tắc**, không phải kết luận nguyên nhân, dự báo hoặc khuyến nghị chính sách tự động.
- **Nghiệm thu:** Insight nào cũng liên kết với phép tính và dữ liệu đầu vào; khi điều kiện dữ liệu thay đổi, insight được cập nhật/ẩn phù hợp.
- **Ưu tiên:** P2.

## A10. Chẩn đoán chất lượng dữ liệu và hoạt động nguồn

- **Trạng thái:** ĐÃ CÓ `/admin/operations` tái sử dụng Live diagnostics; chế độ Live cũ vẫn khả dụng trên `/admin?mode=live`.
- **Thông tin:** Số nguồn đang hoạt động; dữ liệu mới/cũ; tuổi cache; thu thập thành công/kỳ vọng; độ phủ tỉnh/trạm; số vị trí bị sai ánh xạ; khoảng dữ liệu thiếu; lỗi kết nối.
- **UI:** Health status theo nguồn, trend chất lượng nguồn, bảng cảnh báo, chi tiết lý do, thời điểm gần nhất.
- **Quy tắc:** Hiển thị lỗi vận hành có dữ liệu kiểm chứng; không suy trạng thái healthy chỉ vì frontend load thành công.
- **Nghiệm thu:** Operator truy vết được nguồn nào không cập nhật và chất lượng của số liệu đang ảnh hưởng đến trang nào.
- **Ưu tiên:** P1 tái tổ chức, vì phần lớn dữ liệu đã có.

## A11. Cảnh báo nội bộ về chất lượng và vận hành

- **Trạng thái:** ĐỀ XUẤT.
- **Tình huống:** Provider không cập nhật quá ngưỡng; tỷ lệ valid giảm; dữ liệu tỉnh tụt coverage; số lượng lỗi ánh xạ địa lý tăng.
- **Đầu ra:** Danh sách sự kiện, mức độ, thời gian phát hiện, giá trị/tham chiếu, người phụ trách, trạng thái mới/đang xử lý/đóng.
- **Giới hạn:** Không đồng nhất cảnh báo **hệ thống dữ liệu** với cảnh báo **rủi ro sức khỏe**.
- **Nghiệm thu:** Sự kiện không lặp vô hạn; có timestamp, người xử lý và audit trail.
- **Ưu tiên:** P2/P3.

## A12. Quản lý người dùng và phân quyền

- **Trạng thái:** CHƯA CÓ.
- **Chức năng:** Tạo/mời tài khoản Expert, cấp/thu hồi vai trò, khóa/mở tài khoản, xem lần đăng nhập cuối, kiểm tra danh sách phiên, audit thay đổi vai trò.
- **Phạm vi an toàn:** Không hiển thị mật khẩu; không quản lý người dùng bằng sửa trực tiếp bản ghi token; không cấp quyền Admin qua client.
- **Nghiệm thu:** Người bị thu hồi quyền không thể tiếp tục gọi API quản trị; thông tin quyền cập nhật rõ ràng sau refresh/đăng nhập lại theo cơ chế token/session đã chọn.
- **Ưu tiên:** P0 bắt buộc để hệ thống ba vai trò có ý nghĩa.

## A13. Quản lý nội dung / xuất bản insight (tùy chọn)

- **Trạng thái:** ĐỀ XUẤT ở giai đoạn nâng cao.
- **Chức năng:** Expert gửi bản phân tích để duyệt; Leader đánh dấu nội dung nên đưa vào báo cáo; Admin xuất bản thông cáo/bản tin có người chịu trách nhiệm.
- **Quy trình:** Draft → Review → Approved → Published → Archived. Mỗi bước ghi người, thời điểm và phiên bản.
- **Giới hạn:** Không tự tạo báo cáo khoa học được phê duyệt từ số liệu chưa đủ điều kiện.
- **Nghiệm thu:** Bản nháp chưa duyệt không xuất hiện trên Public.
- **Ưu tiên:** P3, không thuộc MVP.

## 7.1. Kịch bản Leadership mẫu

### Kịch bản AD-U01: Xác định 10 tỉnh đáng chú ý nhất năm 2025

1. Leader chọn PM2.5, nguồn nhất quán, năm 2025, điều kiện coverage.
2. Bảng ưu tiên xếp theo median hoặc mean đã công bố, kèm P90 và coverage.
3. Các tỉnh không đủ điều kiện được tách riêng; không xếp hạng như tỉnh có giá trị thấp.
4. Chọn một tỉnh để xem xu hướng nhiều năm và giải thích vị trí.
5. Xuất báo cáo danh sách kèm phương pháp.

### Kịch bản AD-U02: Theo dõi thay đổi 2024–2025

1. Chọn kỳ nền 2024 và kỳ so sánh 2025 cùng nguồn, cadence và chất.
2. Bản đồ delta và bảng tăng/giảm xuất hiện cho các tỉnh đủ phủ ở cả hai kỳ.
3. Bấm một tỉnh để xem series theo tháng và chất lượng dữ liệu.
4. Lưu hình, tạo báo cáo; **không kết luận nguyên nhân của thay đổi**.

### Kịch bản AD-U03: Điều tra một nguồn dữ liệu suy giảm

1. Operator thấy trạng thái `stale` của provider.
2. Mở Operations để kiểm tra thời điểm quan trắc cuối, lần thu thập, cache và độ phủ.
3. Xem danh sách địa điểm liên quan, ghi nhận sự kiện và chuyển cho người xử lý.
4. Sau khắc phục, xác nhận chất lượng dữ liệu và đóng sự kiện.

# 8. DANH MỤC BIỂU ĐỒ, BẢN ĐỒ, BẢNG VÀ BÁO CÁO

## 8.1. Danh mục trực quan hóa đã có theo bản kiểm kê

| ID | Thành phần hiện tại | Trang | Mục đích / ghi chú |
|---|---|---|---|
| V-C01 | Live Choropleth + marker/cluster WAQI | Public/Admin Live | AQI trạm và AQI điểm đại diện; không phải trung bình tỉnh |
| V-C02 | Historical Choropleth 34 tỉnh | Public/Admin Historical | AQI/giá trị chỉ số theo phạm vi đã chọn |
| V-C03 | Line Chart lịch sử, chế độ một quan sát | Public/Admin/Province | Xu hướng theo giờ/3 giờ/ngày/tháng |
| V-C04 | Lịch AQI 12 tháng | Public/Admin/Province | Phân loại AQI từng ngày và ngày thiếu |
| V-C05 | Top 5 tỉnh, thanh ngang | Admin Historical | Xếp hạng chỉ số đã chọn |
| V-C06 | Bar Chart xu hướng phát thải tháng/năm | Admin Emissions | Tổng quốc gia theo kỳ |
| V-C07 | Thanh ngang theo ngành | Admin Emissions | Cơ cấu ngành |
| V-C08 | Thanh ngang theo phân ngành | Admin Emissions | Cơ cấu phân ngành |
| V-C09 | Lịch 24 giờ QCVN | User/Admin Exceedances | Trạng thái đủ điều kiện, hiện không có kết quả hợp lệ |
| V-C10 | Progress Bar lý do loại QCVN | Admin Exceedances | Đếm nhóm không đủ điều kiện |
| V-C11 | Bảng chi tiết quan sát | Component Historical User chưa route | 50 dòng/trang, CSV; đã bỏ khỏi Admin Historical |
| V-C12 | Bảng lịch sử provider | User/Admin Historical | Series, snapshot, địa điểm, AQI nguồn |
| V-C13 | Bảng chẩn đoán Live | Admin Live | Vị trí, tình trạng dữ liệu và provider |
| V-C14 | Bảng khu vực ưu tiên | Admin Historical | Có UI, dữ liệu hiện rỗng |
| V-C15 | Bảng nguồn phát thải | Admin Emissions | 25 dòng/trang, CSV của trang hiện tại |
| V-C16 | Bảng ứng viên đối chiếu QCVN | User/Admin Exceedances | Eligibility và lý do loại |

## 8.2. Danh mục trực quan hóa cần bổ sung

| ID | Biểu đồ / bảng | Khu vực | Đầu vào chính | Đầu ra / câu hỏi | Ưu tiên | Phụ thuộc |
|---|---|---|---|---|---|---|
| V-P01 | Quick AQI card + giải thích | Public | Nguồn Live, địa điểm | Giá trị và ý nghĩa | P1 | Chuẩn hóa metadata |
| V-P02 | Mini-trend và thay đổi kỳ | Public | Chuỗi cùng nguồn | Tuần này khác tuần trước thế nào? | P2 | Độ phủ so sánh |
| V-E01 | Multi-line Chart | Expert | N chuỗi đồng cadence | So sánh nhiều tỉnh/năm | P1 | Query multi-series |
| V-E02 | Small Multiples | Expert | Các chuỗi khác đơn vị/nhóm | So sánh hình dạng biến động | P2 | Metadata đơn vị |
| V-E03 | Rolling Average Line | Expert | Chuỗi theo thời gian | Giảm nhiễu, xem xu hướng | P1 | Window, gap policy |
| V-E04 | Histogram | Expert | Tập giá trị | Phân bố lệch/đa đỉnh? | P1 | Cách chia bins |
| V-E05 | Box Plot | Expert | Giá trị theo nhóm | Phân bố giữa tỉnh/mùa | P1 | n theo nhóm |
| V-E06 | ECDF / Violin (tùy chọn) | Expert | Tập số liệu đủ mẫu | Phân bố tích lũy/mật độ | P3 | Sample-size rule |
| V-E07 | Year–Month Heatmap | Expert | Tháng theo năm | Mùa vụ dài hạn | P1 | Coverage tháng |
| V-E08 | Monthly Seasonal Box Plot | Expert | Nhiều năm | Mùa nào biến động mạnh? | P1 | Ghép tháng/mùa |
| V-E09 | Hour-of-Day Profile | Expert | Dữ liệu giờ/3 giờ | Chu kỳ ngày | P2 | Timezone + cadence |
| V-E10 | Correlation Matrix | Expert | Cặp biến đồng thời | Hệ số tương quan | P1 | Paired data |
| V-E11 | Scatter Plot | Expert | Hai biến cùng sample key | Đám mây điểm và fit | P1 | Pairing logic |
| V-E12 | Lag Correlation | Expert | Hai series đều cadence | Quan hệ theo độ trễ | P3 | Autocorrelation caveat |
| V-E13 | Wind / Pollution Rose | Expert | u/v gió và ô nhiễm | Hướng gió và nồng độ | P2 | Vector convention |
| V-E14 | Difference Map | Expert/Admin | Hai kỳ tương thích | Tỉnh nào tăng/giảm? | P1 | Coverage cả hai kỳ |
| V-E15 | Side-by-side Maps | Expert | Kỳ A/B | So sánh trực tiếp | P2 | Chuẩn thang màu |
| V-E16 | Observed vs Modeled 1:1 | Expert | Cặp model/observed | Sai lệch mô hình | P3 | Ghép cặp hợp lệ |
| V-E17 | Residual Plot / Histogram | Expert | Cặp model/observed | Cấu trúc sai số | P3 | Như trên |
| V-E18 | Anomaly Series / Calendar | Expert | Baseline lịch sử | Khi nào bất thường? | P2 | Baseline + min n |
| V-E19 | Coverage Heatmap | Expert/Operations | Số mẫu hợp lệ/kỳ vọng | Tháng/tỉnh nào thiếu? | P1 | Quality metadata |
| V-E20 | QCVN Eligibility Funnel | Expert/Operations | Ứng viên + lý do loại | Vì sao chưa đánh giá được? | P1 | Exceedances API |
| V-E21 | Threshold Time Series | Expert/Admin | Cửa sổ đủ điều kiện | Kỳ nào vượt mức tham chiếu? | P3 | QCVN verified |
| V-E22 | Source Location Map | Expert/Admin | Nguồn điểm đã xác minh | Phân bố nguồn phát thải | P3 | Tọa độ + đơn vị |
| V-A01 | Priority Areas Table | Leadership | PM2.5, xu hướng, độ phủ | Xếp hạng minh bạch | P0/P1 | Aggregate mới |
| V-A02 | Priority Criteria Breakdown | Leadership | Tiêu chí và xếp hạng | Vì sao đứng thứ N? | P2 | Định nghĩa chỉ số |
| V-A03 | Delta Ranking / Slope Chart | Leadership | Kỳ A/B | Tỉnh nào thay đổi mạnh? | P1 | Comparator |
| V-A04 | Executive Report Preview | Leadership | Kỳ và các KPI | Tạo báo cáo quản lý | P2 | Template + version |
| V-A05 | Provider Health Table | Operations | Trạng thái nguồn/cache | Nguồn nào cần kiểm tra? | P1 | API diagnostics cũ |
| V-A06 | Quality Incident Timeline | Operations | Sự kiện đã ghi nhận | Lỗi kéo dài bao lâu? | P3 | Event storage |

## 8.3. Quy tắc chọn biểu đồ thay vì “càng nhiều càng tốt”

- **Biến đổi theo thời gian:** Line/Area và khoảng thiếu rõ ràng.
- **So sánh phân bố giữa nhóm:** Box Plot/ECDF, tránh chỉ so trung bình.
- **Kiểm tra quan hệ hai biến:** Scatter + correlation, kèm n và ghép cặp hợp lệ.
- **Tính mùa vụ:** Heatmap năm–tháng, profile theo giờ và Box Plot tháng.
- **Đối chiếu hai giai đoạn:** Difference Map hoặc slope chart, màu đối xứng quanh 0 nếu ý nghĩa delta cho phép.
- **Xem chất lượng dữ liệu:** Coverage heatmap, table, gap timeline; không dùng biểu đồ đẹp che khuất dữ liệu thiếu.
- **Phân tích thứ hạng:** Bar chart và bảng tiêu chí; luôn hiển thị điều kiện đủ phủ.
- **Phát thải:** Cơ cấu ngành / nguồn điểm / thời gian; không cộng các cấp tổng hợp chồng nhau.

## 8.4. Bảng yêu cầu thao tác chung cho biểu đồ

| Hành vi | Quy định |
|---|---|
| Tooltip | Giá trị, đơn vị, thời điểm, địa điểm, nguồn, quality, aggregation và số mẫu nếu liên quan |
| Trục thời gian | Dùng timestamp có timezone; tick không mơ hồ; phân biệt ngày/tháng/năm |
| Trục giá trị | Nhãn đơn vị rõ; không gán 0 cho null; không cắt trục gây hiểu sai mà không báo |
| Missing values | Gap/ô trung tính/chú giải riêng; không nối điểm xuyên kỳ dài theo mặc định |
| Hover & keyboard | Có thể xem nội dung bằng focus hoặc bảng thay thế |
| Export | Ít nhất CSV số liệu và SVG hình cho biểu đồ mới khi khả thi |
| Quality marker | Biểu thị dữ liệu cũ, mô hình, chưa đủ phủ, thiếu/invalid |
| Source attribution | Có nhãn nguồn, phương pháp và cập nhật lần cuối |
| Filter persistence | Bộ lọc tương ứng URL hoặc session có kiểm soát; tránh lưu token |
| Empty state | Giải thích rõ lý do: không có dữ liệu, không có biến, không đủ mẫu, thiếu điều kiện |

# 9. PHƯƠNG PHÁP TÍNH TOÁN, ĐIỀU KIỆN KHOA HỌC VÀ QUY TẮC HIỂN THỊ

> Các công thức dưới đây là **phương án đặc tả** để nhóm phát triển lựa chọn và thống nhất. Chúng không khẳng định API hiện tại đã tính theo đúng công thức, đặc biệt khi nguồn chỉ công bố các aggregate khác. Cần đối chiếu định nghĩa trường và kiểm thử trước khi triển khai.

## 9.1. Bản ghi quan sát và metadata tối thiểu

Mỗi observation dùng cho Expert nên truy xuất được các trường logic:

- `value`: giá trị số hoặc null, không ép null thành 0.
- `unit`: đơn vị gốc chuẩn hóa nếu đã được xác minh.
- `metric`: đại lượng PM2.5, NO₂, O₃, t2m ... hoặc AQI có method.
- `source`: tên/tập dữ liệu/series/provider.
- `spatial_support`: trạm điểm, điểm đại diện, lưới mô hình, tổng hợp tỉnh.
- `location_id`: định danh vùng/trạm có ý nghĩa ổn định.
- `timestamp`, `timezone` hoặc timestamp UTC kèm quy tắc hiển thị.
- `cadence`, `aggregation_method`, `aggregation_window`.
- `quality_status`, `validity_reason`, `coverage`, `sample_count`, `expected_count` khi áp dụng.
- `method_version`, `publication_timestamp` nếu có.

## 9.2. Số mẫu hợp lệ và độ phủ

Với tập mốc quan sát kỳ vọng `T`, đặt `n_expected = |T|`, `n_valid` là số mốc có giá trị hợp lệ theo quy tắc nguồn, và:

`coverage = n_valid / n_expected` khi `n_expected > 0`.

Không tính `n_expected` bằng số dòng có sẵn trong database, vì như vậy khoảng thiếu hoàn toàn sẽ biến mất khỏi mẫu số. Số mốc kỳ vọng phải tính theo khoảng thời gian, cadence, trường hợp biên và chính sách công bố của nguồn.

**Gợi ý chính sách ban đầu:** `min_coverage` nên là tham số theo từng phân tích, ví dụ 70%, 80% hoặc 90% **chỉ là mức ví dụ thiết kế**, chưa phải ngưỡng khoa học/quy định mặc định. Tránh dùng một ngưỡng cho mọi sản phẩm dữ liệu và mọi kỳ trung bình.

## 9.3. Trung bình, trung vị, độ lệch chuẩn

- **Mean:** `mean = sum(x_i) / n` trên quan sát hợp lệ.
- **Median:** Phân vị 50% của tập hợp lệ.
- **Standard deviation:** Nêu rõ dùng mẫu `s = sqrt(sum((x_i - mean)^2)/(n-1))` khi `n>1`, hay độ lệch chuẩn tổng thể tùy bài toán.
- **Quantiles:** P25, P75, P90, P95 cần một phương pháp nội suy phân vị thống nhất; tài liệu kỹ thuật của API phải công bố phương pháp.
- **IQR:** `P75 - P25`.

**Cảnh báo:** Trung bình mẫu ở những khoảng không đều không tự động là trung bình theo thời gian. Nếu quan sát đại diện các thời lượng khác nhau, phải cân nhắc trung bình có trọng số theo thời gian hợp lệ.

## 9.4. Trung bình trượt (Rolling Average)

Tại mốc `t`, lấy tập mốc nằm trong cửa sổ quy định; chỉ tính khi đủ số mẫu / độ phủ. Ví dụ rolling mean 7 ngày của dữ liệu ngày cần thông tin đủ ít nhất số ngày hợp lệ do nhóm thiết kế công bố.

- Không đưa giá trị rolling qua một khoảng thiếu dữ liệu dài rồi biểu diễn như một chuỗi liên tục.
- Tham số cửa sổ nên công bố dưới dạng `k điểm` hay `k ngày`, vì hai cách này khác nhau nếu cadence/gaps không đều.
- Phân biệt trung bình trượt phục vụ trực quan và phép tính kỳ trung bình theo tiêu chuẩn QCVN.

## 9.5. Chênh lệch tuyệt đối và phần trăm

Cho hai kỳ tương thích A và B:

`delta_abs = B - A`  
`delta_pct = ((B - A) / |A|) × 100` khi `A != 0` và định nghĩa % có ý nghĩa.

Với chỉ số luôn không âm như nồng độ, dùng mẫu số là `A` khi A dương là thông lệ. Với biến có thể âm, việc biểu diễn `%` dễ khó hiểu, nên ưu tiên delta tuyệt đối hoặc phương pháp chuẩn hóa khác.

**Bắt buộc:** Hai kỳ cùng nguồn, biến, đơn vị, aggregation/cadence hoặc có phép chuẩn hóa được chứng minh; hiển thị coverage từng kỳ. Nếu kỳ gốc không hợp lệ hoặc bằng 0, đánh dấu `% thay đổi: không xác định`.

## 9.6. Tương quan Pearson và Spearman

Với các cặp quan sát `(x_i,y_i)` đồng bộ theo định nghĩa:

`r = cov(x,y) / (std(x) × std(y))` khi cả hai chuỗi biến thiên và n đủ.

Spearman áp dụng tương quan Pearson trên thứ hạng của các giá trị, với quy tắc xử lý đồng hạng nhất quán.

**Quy tắc triển khai:**

1. Định nghĩa key ghép cặp theo thời điểm và spatial support.
2. Bỏ các cặp null/invalid, **không thay 0**.
3. Kiểm tra `n_pairs` tối thiểu và độ biến thiên cả hai chuỗi.
4. Tùy phân tích, chia nhóm mùa và xem tương quan riêng; không so hệ số giữa các nhóm khi số mẫu chênh lệch quá lớn mà không thông báo.
5. Hiển thị hệ số, n, nguồn, thời kỳ và cảnh báo tương quan ≠ nhân quả.

## 9.7. So sánh mô hình – quan trắc

Khi đã có `n` cặp hợp lệ và **cùng loại đại lượng**:

- `error_i = model_i - observed_i`.
- `Bias = (1/n) × sum(error_i)`.
- `MAE = (1/n) × sum(|error_i|)`.
- `RMSE = sqrt((1/n) × sum(error_i²))`.
- `r` là hệ số tương quan nếu đủ điều kiện.

**Đừng triển khai chỉ bằng công thức:** Độ tin cậy chủ yếu phụ thuộc cách ghép trạm–grid, thời gian, đơn vị, kỳ trung bình, kiểm soát chất lượng và việc hai giá trị có cùng phạm vi đại diện hay không.

## 9.8. Phát hiện bất thường thống kê

Một phương án minh bạch cho MVP:

- Baseline `b` = median của cùng tháng/mùa trong các năm nền có đủ dữ liệu.
- Deviation `d_t = x_t - b`.
- Robust score (nếu đủ dữ liệu) `z_robust = (x_t - median) / (1.4826 × MAD)` khi MAD > 0; `MAD = median(|x_i - median(x)|)`.
- Điều kiện gắn cờ là một ngưỡng do người phân tích chọn với định nghĩa rõ, chẳng hạn score lớn hơn một giá trị đã công bố.

Nếu baseline chưa đủ năm hoặc MAD = 0, chuyển sang trạng thái “không tính được” hoặc một phương pháp khác được công bố, không ép giá trị vô hạn. Không gọi bất thường là vượt chuẩn hoặc sự cố.

## 9.9. Bản đồ chênh lệch và xếp hạng

Với mỗi tỉnh, tính A/B trên cùng quy tắc tổng hợp; chỉ tạo `delta` khi **cả hai kỳ** đạt điều kiện tối thiểu. Đặt màu trung tính cho 0, hai chiều màu khác nhau cho tăng/giảm, vùng thiếu màu riêng. Khi dùng xếp hạng dựa trên trung bình, nêu rõ độ phủ và tính đại diện của grid mô hình.

## 9.10. Điểm ưu tiên đa tiêu chí (chỉ khi thực sự cần)

Nếu lãnh đạo yêu cầu một `priority_score`, cần chốt trước:

1. Danh mục tiêu chí và ý nghĩa môi trường của từng tiêu chí.
2. Cách chuẩn hóa (ví dụ min-max trong một **tập tham chiếu cố định**, tránh thay đổi điểm chỉ vì người dùng đổi bộ lọc).
3. Trọng số của từng tiêu chí, người phê duyệt và phiên bản.
4. Chính sách khi thiếu một tiêu chí (không mặc định bù điểm 0).
5. Kiểm tra độ nhạy xếp hạng khi thay trọng số.
6. Gắn nhãn **“Điểm ưu tiên phân tích của hệ thống”**, không phải chỉ số rủi ro sức khỏe hay chuẩn pháp lý.

**Lựa chọn an toàn ở MVP:** Xếp hạng đơn tiêu chí PM2.5/P90/biến động + hiển thị coverage, dễ giải thích và ít rủi ro phương pháp hơn một điểm tổng hợp chưa được thẩm định.

## 9.11. Những quy tắc bắt buộc cho QCVN

- Phân biệt **QCVN 05:2023/BTNMT** với ngưỡng AQI và các khuyến nghị quốc tế.
- Một kết quả đối chiếu phải có: chất, loại nồng độ, đơn vị, điều kiện tham chiếu nếu liên quan, thời kỳ trung bình, nguồn, số mẫu tối thiểu, phương pháp tính kỳ trung bình, hiệu lực văn bản, cờ đủ điều kiện.
- Thiếu một yếu tố trọng yếu thì kết quả đánh giá là `Chưa xác định` hoặc `Không đủ điều kiện` với lý do cụ thể.
- `0 cửa sổ vượt` chỉ có nghĩa khi tồn tại cửa sổ đánh giá hợp lệ.
- Thống kê vượt chuẩn không đồng nghĩa xác nhận vi phạm pháp lý; chú ý điều kiện nguồn/đại diện không gian.
- Nếu sau này cho chuyển chuẩn tham chiếu, không so trực tiếp các cửa sổ có kỳ trung bình khác nhau.

## 9.12. Phát thải: các điều kiện cần xác minh

- Đơn vị cho từng chất và series, ví dụ khối lượng/chỉ số có chứng cứ nguồn.
- Hệ thống ngành và phân ngành; nguyên tắc tổng quốc gia, ngành, phân ngành **không cộng hai lần**.
- Mốc thời gian quan trắc/báo cáo và tính đầy đủ kỳ.
- Nguồn điểm khác vùng tổng hợp; kiểm tra tọa độ, hệ quy chiếu và chất lượng ánh xạ tỉnh.
- Khối lượng phát thải là một loại đại lượng khác với nồng độ môi trường/điểm AQI; không vẽ cùng trục như thể chúng tương đương.

# 10. KHẢ NĂNG DỮ LIỆU, YÊU CẦU API VÀ HỢP ĐỒNG KẾT QUẢ

## 10.1. Các API đã được ghi nhận trong bản kiểm kê

| API / nhóm | Chức năng web hiện liên quan | Lưu ý |
|---|---|---|
| `/api/live/*` | Bản đồ Live, chi tiết địa điểm, diagnostics | Dữ liệu từ WAQI và API Ninjas; trạng thái realtime/cache |
| `/api/dashboard` | Historical Public | Bản đồ, trend, KPI, bảng quan sát |
| `/api/admin/dashboard` | Historical Admin | Có các mảng trả rỗng cho một số tính năng |
| `/api/admin/priorities` | Xếp hạng PM2.5 năm CAMS | GET, quyền admin; đã có code và test fixture, chưa kiểm thử Trino thật |
| `/api/gold/*` | Lịch tỉnh, history, environmental, quality | Chỉ mô tả theo tài liệu; chưa kiểm tra endpoint cụ thể ngoài các mục được nêu |
| `/api/gold/provinces/:code/aqi-calendar` | Lịch AQI 12 tháng | Đã được ghi trong bản kiểm kê |
| `/api/gold/provider/history*` | Lịch sử provider | Phân trang theo cursor |
| `/api/exceedances/summary` | Eligibility QCVN | Chưa đủ điều kiện tính vượt production |
| `/api/admin/emissions/*` | Trang phát thải | Đơn vị và mapping còn giới hạn |
| `/api/dashboard/analytics` | Thành phần `PollutionAnalytics` chưa được gắn route | **Có mã trong repository nhưng không phải chức năng web hiện hành** |

**Quan trọng:** Các endpoint ở mục 10.2 là **đường dẫn thiết kế gợi ý**, trừ `/api/admin/priorities` đã được triển khai. Khi hiện thực, nhóm có thể mở rộng API hiện hữu thay vì tạo mới để tránh trùng lặp.

## 10.2. Danh sách API đề xuất theo nhiệm vụ

| API đề xuất | Method | Mục đích | Quyền | Ưu tiên |
|---|---|---|---|---|
| `/api/auth/me` | GET | Xác định người đang đăng nhập và vai trò | Auth | P0 |
| `/api/expert/catalog` | GET | Nguồn/chất/vùng/cadence/đơn vị khả dụng | Expert | P1 |
| `/api/expert/availability` | GET | Coverage, khoảng thiếu theo nguồn, biến, tỉnh | Expert | P1 |
| `/api/expert/timeseries` | POST | Truy vấn N series đồng bộ / phân nhóm | Expert | P1 |
| `/api/expert/distribution` | POST | Mean, median, quantile, histogram, boxplot | Expert | P1 |
| `/api/expert/seasonality` | POST | Year–Month, Monthly Box Plot | Expert | P1 |
| `/api/expert/correlation` | POST | Cặp hợp lệ, Pearson/Spearman, matrix | Expert | P1 |
| `/api/expert/spatial-comparison` | POST | So sánh tỉnh/kỳ và delta | Expert | P1/P2 |
| `/api/expert/anomalies` | POST | Baseline và danh sách bất thường | Expert | P2 |
| `/api/expert/validation` | POST | Cặp model–observed và error metrics | Expert | P3 / có điều kiện |
| `/api/expert/analyses` | GET/POST | Danh sách, lưu cấu hình | Expert | P2 |
| `/api/expert/analyses/:id` | GET/PATCH/DELETE | Đọc/sửa/xóa phân tích của chủ sở hữu | Expert | P2 |
| `/api/admin/priorities` | GET | Đã triển khai xếp hạng PM2.5 năm có điều kiện; cần kiểm thử Gold thực | Admin | P0 |
| `/api/admin/comparisons` | POST | So hai kỳ nhiều tỉnh | Leader/Admin | P1 |
| `/api/admin/reports` | GET/POST | Danh sách / tạo báo cáo | Leader/Admin | P2 |
| `/api/admin/operations/health` | GET | Sức khỏe nguồn, tổng hợp diagnostics | Operator/Admin | P1 |
| `/api/admin/users` | GET/POST/PATCH | Quản lý tài khoản và vai trò | System Admin | P0 |

## 10.3. Cấu trúc request tham khảo cho phân tích Expert

```json
{
  "sources": ["CAMS"],
  "metrics": ["pm25"],
  "locations": ["province_code_A", "province_code_B"],
  "time_range": {"start": "2020-01-01", "end": "2025-12-31"},
  "cadence": "monthly",
  "aggregation": "mean",
  "min_coverage": 0.8,
  "missing_policy": "exclude_and_mark_gap",
  "timezone": "Asia/Ho_Chi_Minh",
  "analysis": {"type": "seasonality", "group_by": ["year", "month"]}
}
```

**Đây là JSON minh họa hợp đồng gợi ý**, không phải request được xác nhận đang chạy. Mã tỉnh ở ví dụ là placeholder; API thực dùng mã tỉnh từ catalog chính thức của ứng dụng.

## 10.4. Cấu trúc response khuyến nghị

```json
{
  "status": "ok",
  "data": [],
  "metadata": {
    "source": "CAMS",
    "metric": "pm25",
    "unit": "<unit_from_verified_catalog>",
    "cadence": "monthly",
    "timezone": "Asia/Ho_Chi_Minh",
    "aggregation": "mean",
    "publication_version": "<version_or_null>",
    "method_version": "expert-seasonality-v1"
  },
  "quality": {
    "expected_count": null,
    "valid_count": null,
    "coverage": null,
    "excluded_count": null,
    "warnings": []
  },
  "limitations": [],
  "eligibility": {"eligible": true, "reasons": []}
}
```

Một response sản xuất cần schema chặt chẽ hơn, gồm địa điểm/giá trị/đơn vị của từng series và các enum trạng thái, nhưng nên nhất quán các nhóm `data`, `metadata`, `quality`, `limitations`, `eligibility`. Trường thiếu dùng `null`/trạng thái rõ ràng, không thay bằng số 0.

## 10.5. Ma trận dữ liệu phục vụ tính năng

| Dữ liệu / thuộc tính | Chức năng hưởng lợi | Mức chắc chắn từ bản kiểm kê | Điều kiện bổ sung |
|---|---|---|---|
| CAMS chuỗi lịch sử theo tỉnh | Trend, mùa vụ, thống kê, không gian | Có mặt trong Historical | Kiểm tra coverage/cadence/aggregation cho từng biến |
| CAMS biến khí tượng | Correlation, wind analysis | Có chỉ số khí tượng trong metadata | Đảm bảo ghép cặp và đơn vị |
| WAQI Live | Public Live, diagnostics | Đã có | Độ mới và chất lượng trạm |
| API Ninjas Live | Public Live, điểm đại diện tỉnh | Đã có | Không gọi là trung bình tỉnh |
| Lịch sử provider Gold | Xem history, so nguồn | Có khối history | Xác minh có **nồng độ tương thích và thời gian đủ** trước khi validation |
| Calendar AQI theo tỉnh | Public/Expert seasonality | Đã có lịch ngày | Không tự quy đổi AQI ngày thành nồng độ tháng |
| Climate TRACE | Trend ngành, phân ngành, nguồn | Trang Emissions đã có | Đơn vị/địa lý chưa xác minh |
| QCVN eligibility | Phân tích khả năng đánh giá | Đã có | Đầu ra vượt chuẩn chỉ sau xác minh |
| Tài khoản/vai trò | Expert, Admin | Chưa có | Xây dựng auth và RBAC |
| Phiên phân tích đã lưu | Expert | Chưa có | CSDL ứng dụng, ownership |
| Báo cáo điều hành | Admin | Chưa có | Lưu cấu hình, version, export |

## 10.6. Yêu cầu dữ liệu cho các loại phân tích

### Cấp 1 – Có thể ưu tiên với tập lịch sử hiện tại (sau khi kiểm tra API)

- Multi-line theo nhiều tỉnh từ cùng nguồn, cùng biến.
- Mean/median/quantiles/Box Plot/Histogram theo tập dữ liệu đã công bố.
- Year–Month Heatmap, seasonal profile theo các tháng thực có.
- Difference Map giữa hai kỳ có data coverage đủ.
- Correlation giữa biến được đồng bộ từ cùng nguồn/khu vực/thời gian.
- Coverage Matrix và báo cáo missing data.

### Cấp 2 – Cần bổ sung hợp đồng backend hoặc chức năng phụ trợ

- Lưu phiên phân tích cá nhân; lịch sử báo cáo.
- Anomaly Detection với baseline và min sample rule.
- Wind/Pollution Rose sau khi xác định vector gió và phương pháp.
- KPI khu vực ưu tiên, báo cáo điều hành có truy vết tính toán.

### Cấp 3 – Phụ thuộc kiểm chứng khoa học/nguồn đặc biệt

- CAMS vs WAQI validation bằng nồng độ tại trạm.
- Kết quả vượt QCVN có ý nghĩa dựa trên kỳ trung bình hợp lệ.
- Bản đồ phát thải tỉnh và phân tích phát thải–ô nhiễm.
- Suy luận nguồn gây ô nhiễm, dự báo hoặc đánh giá tác động chính sách.

## 10.7. Khuyến nghị về việc đặt logic phân tích

Các chỉ số như quantile, rolling average, correlation, coverage và priority ranking nên có **một định nghĩa chuẩn duy nhất**, tốt nhất được tính và kiểm thử ở phía dịch vụ phân tích/backend. Frontend tập trung lựa chọn tham số, trình bày dữ liệu, thao tác và xuất kết quả; tránh hai màn hình tự tính cùng KPI bằng hai công thức khác nhau.

Đặc biệt:

- Đừng để frontend tự tạo đủ mẫu QCVN nếu backend chưa có eligibility.
- Đừng để trang Admin xếp hạng bằng con số đã format/round; xếp hạng trên giá trị số gốc và tie-break được định nghĩa.
- Đừng để chart tự nội suy/null-to-zero trong data transform.
- Đừng sử dụng `source` làm nhãn duy nhất nếu một provider có nhiều series/phương pháp/phiên bản.

# 11. CHỨC NĂNG DÙNG CHUNG, UX/UI, TIẾP CẬN VÀ CHẤT LƯỢNG SẢN PHẨM

## 11.1. Bộ lọc đồng nhất

Cần một hệ thống chọn khoảng thời gian và chỉ số thống nhất: nguồn, vùng, chỉ số, độ phân giải, thời gian, loại đại lượng, chất lượng; các lựa chọn phụ thuộc phải tự vô hiệu hóa khi không phù hợp. Ví dụ, nếu chọn AOD thì các chức năng tính AQI bề mặt phải không khả dụng.

## 11.2. Giải thích khả dụng / không khả dụng

Một nút phân tích bị vô hiệu hóa cần hiển thị lý do, ví dụ:

- “Nguồn này không có dữ liệu theo giờ.”
- “Hai chỉ số có đơn vị hoặc hỗ trợ không gian không tương thích.”
- “Không có cặp quan trắc và mô hình trùng thời điểm.”
- “Chưa đủ điều kiện đối chiếu QCVN vì thiếu thông tin kỳ trung bình.”
- “Độ phủ hai giai đoạn chưa đạt mức lọc đã chọn.”

## 11.3. Quy ước trạng thái dữ liệu

| Trạng thái | Ý nghĩa | UI cần hiển thị |
|---|---|---|
| `available` | Có dữ liệu hợp lệ theo điều kiện hiện tại | Giá trị + nguồn + mốc |
| `partial` | Một phần dữ liệu/coverage chưa đầy đủ | Giá trị kèm cảnh báo mức phủ |
| `stale` | Giá trị cũ hơn ngưỡng nguồn | Nhãn “Cũ”, thời điểm cuối |
| `missing` | Không có bản ghi/giá trị cho mốc | Khoảng trống hoặc dấu `—` |
| `invalid` | Bản ghi tồn tại nhưng không hợp lệ | Giải thích lý do; không tính vào thống kê |
| `ineligible` | Không đủ điều kiện phương pháp | Không đưa ra kết luận định lượng tương ứng |
| `unpublished` | Chưa có phiên công bố | Empty state, không tự dùng mock |
| `error` | Lỗi truy vấn/kết nối | Retry và thông tin lỗi thân thiện |

## 11.4. Đồng nhất thuật ngữ

- `AQI` không đồng nghĩa `nồng độ`.
- `Chỉ số AQI tại trạm` không đồng nghĩa `AQI toàn tỉnh`.
- `Điểm đại diện` không phải `giá trị trung bình tỉnh`.
- `Mô hình/tái phân tích` khác `quan trắc trực tiếp`.
- `Dữ liệu mới nhất hệ thống nhận` có thể khác `thời điểm môi trường được quan trắc`.
- `Số mẫu hợp lệ` khác `số dòng trong bảng`.
- `Vượt ngưỡng tham chiếu` khác `vi phạm pháp luật`.
- `Phát thải` khác `nồng độ không khí xung quanh`.
- `Tương quan` khác `quan hệ nhân quả`.

## 11.5. Tiêu chí UX chung

1. **Responsive:** Public ưu tiên mobile; Expert Desktop-first nhưng chức năng chính vẫn xem được trên tablet/mobile; Admin phù hợp màn hình họp.
2. **Khả năng tiếp cận:** Tất cả chart có bảng thay thế; màu không là tín hiệu duy nhất; keyboard focus và nhãn dễ hiểu.
3. **Hiệu năng:** Phân trang/giới hạn chuỗi; chỉ tải dữ liệu chi tiết khi mở module; server-side aggregate với truy vấn dài.
4. **Xuất dữ liệu:** Nói rõ “toàn bộ bộ lọc” hay “trang hiện tại”, số dòng/tệp, dạng dữ liệu và metadata.
5. **Tính nhất quán:** Cùng một chỉ số/nguồn/kỳ phải cho ra cùng kết quả ở Public/Expert/Admin nếu cùng phương pháp.
6. **Deep link:** Truy cập liên kết chia sẻ tái tạo được bộ lọc hợp lệ theo quyền.
7. **Không lộ thông tin nội bộ:** Chẩn đoán chi tiết hệ thống chỉ dành cho vai trò có quyền; API error trả thông điệp phù hợp.
8. **Tìm hiểu nguồn:** Nguồn và chất lượng dữ liệu luôn có chỗ xem, không chỉ hiện ở tooltip khi hover.

# 12. ĐĂNG NHẬP, PHÂN QUYỀN, BẢO MẬT VÀ QUẢN LÝ PHIÊN

## 12.1. Bài toán phân quyền tối thiểu

Hiện `/admin` được mô tả là chưa có đăng nhập/quyền. Đây là khoảng trống **bắt buộc xử lý** trước khi gọi sản phẩm là ba phân hệ bảo vệ bằng xác thực.

Đề xuất vai trò:

- `guest`: xem Public.
- `expert`: xem Public + workspace phân tích chuyên gia.
- `leader`: xem Public + dashboard điều hành/báo cáo.
- `operator`: xem Public + vận hành dữ liệu; không mặc nhiên có quản trị tài khoản.
- `admin`: quản lý vai trò và các chức năng cấu hình được cấp phép.

Nếu phạm vi đồ án chỉ cần **ba tài khoản/nhóm chính**, có thể triển khai `guest`, `expert`, `admin` trước và tách các quyền `leader`/`operator` bằng permission ở giai đoạn sau. Dù vậy, thiết kế nên cho phép tách mà không sửa toàn bộ route.

## 12.2. Giải pháp xác thực phù hợp

**Phương án 1: Supabase Auth + FastAPI xác minh phiên**

- Ưu điểm: giảm khối lượng triển khai đăng ký/đăng nhập, xác minh email và khôi phục tài khoản.
- Yêu cầu: FastAPI xác minh JWT đúng issuer, audience, chữ ký/khóa, thời gian hết hạn; không tin role do frontend gửi lên; có cơ chế tra quyền ứng dụng được cập nhật có kiểm soát.
- Phù hợp khi ưu tiên hoàn thiện nhiều chức năng phân tích.

**Phương án 2: PostgreSQL ứng dụng + thư viện xác thực backend**

- Ưu điểm: toàn quyền kiểm soát schema, tài khoản và phiên.
- Yêu cầu: password hashing chuẩn hiện đại, chống brute-force, reset token một lần, cơ chế refresh/revocation, bảo vệ phiên và audit.
- Phù hợp nếu mục tiêu đồ án muốn chứng minh rõ phần thiết kế hệ thống xác thực.

**Không khuyến nghị:** Lưu password/token trong bảng Iceberg/MinIO hoặc các bảng phân tích của Lakehouse. CSDL giao dịch/phần mềm Auth đảm nhiệm danh tính; hệ thống phân tích chỉ lưu dữ liệu nghiên cứu/hoạt động đã giảm thiểu định danh khi có nhu cầu thực.

## 12.3. Luồng đăng nhập tham khảo

```text
Khách → /login → Nhà cung cấp Auth / API xác thực
                     ↓
              Xác minh danh tính
                     ↓
             Tra vai trò/permissions
                     ↓
            Public / Expert / Admin
                     ↓
       Mỗi API kiểm tra token + quyền
```

Các hành vi tối thiểu: đăng nhập, đăng xuất, quên mật khẩu, phiên hết hạn, đổi vai trò, khóa tài khoản, thông báo `403 Forbidden`, điều hướng trở về trang ban đầu (chỉ redirect an toàn).

## 12.4. Kiểm soát truy cập trên backend

- Kiểm tra authorization trên **mọi endpoint** Expert/Admin, không chỉ React Router.
- Người dùng Expert chỉ đọc/sửa phân tích của họ trừ khi có quyền chia sẻ rõ.
- Cấm điều khiển quyền bằng query parameter như `role=admin`.
- Hạn chế đăng nhập thất bại, không để lộ tài khoản tồn tại hay không qua lỗi khác biệt tùy mục tiêu bảo mật.
- Logging tối thiểu cho sự kiện đăng nhập, thay đổi role, xuất dữ liệu nhạy cảm và thao tác quản trị; không ghi password, token, nội dung nhạy cảm vào log.
- Cơ chế thu hồi phiên/quyền nhất quán: khi bị thu hồi role, API phải từ chối sau thời gian hiệu lực được chốt rõ (ưu tiên xác minh lại quyền ở server khi gọi API đặc quyền).
- Cấu hình CORS/CSRF/cookie tùy phương án xác thực; không lưu secret trong JavaScript bundle.

## 12.5. Dữ liệu ứng dụng nên lưu ở đâu?

| Dữ liệu | Hệ lưu trữ gợi ý | Mục đích |
|---|---|---|
| Danh tính, email, thông tin xác thực | Nhà cung cấp Auth hoặc PostgreSQL ứng dụng | Đăng nhập |
| Role, permission, profile | PostgreSQL ứng dụng | Phân quyền |
| Saved analyses và filter presets | PostgreSQL ứng dụng | Tính năng Expert |
| User favorites | Local storage (khách) hoặc PostgreSQL (có tài khoản) | Tiện ích cá nhân |
| Báo cáo, cấu hình báo cáo | PostgreSQL metadata; tệp ở storage phù hợp | Báo cáo |
| Audit event | Kho vận hành có kiểm soát | Tra cứu quyền và thao tác |
| Dữ liệu ô nhiễm/phát thải khoa học | Nguồn phân tích hiện tại | Dashboard, Expert, Admin |

# 13. BACKLOG ƯU TIÊN, PHỤ THUỘC VÀ LỘ TRÌNH PHÁT TRIỂN

## 13.1. Định nghĩa mức ưu tiên

- **P0 – Bắt buộc:** Điều kiện cho bảo mật, chia vai trò hoặc sửa lỗi khiến chức năng hiện tại dễ bị hiểu nhầm.
- **P1 – Giá trị lớn, khả thi gần:** Có thể khai thác dữ liệu đã có; tạo chiều sâu phân tích thực tế.
- **P2 – Nâng cao:** Tăng giá trị, cần thêm UI/logic/lưu trữ hoặc có thể trì hoãn.
- **P3 – Có điều kiện/nghiên cứu:** Phụ thuộc dữ liệu và phương pháp; không hứa kết quả trước khi thẩm định.

## 13.2. Backlog hạng mục ưu tiên

| ID | Hạng mục | Vai trò | Ưu tiên | Độ phức tạp ước lượng | Điều kiện / ghi chú |
|---|---|---|---|---|---|
| B01 | Đăng nhập và backend RBAC | Expert/Admin | P0 | M–L | Lựa chọn Auth; test 401/403 |
| B02 | Không cho truy cập trực tiếp `/admin` nếu không có quyền | Admin | P0 | S–M | Cả route và API |
| B03 | Kiểm kê catalog chỉ số/đơn vị/cadence/quality | Tất cả | P0 | M | Để tránh phép so sánh sai |
| B04 | Chuẩn hóa null/coverage/source/metadata | Tất cả | P0 | M | Nền tảng biểu đồ mới |
| B05 | Ưu tiên tỉnh theo một tiêu chí minh bạch | Admin | P1 | M | Không lệ thuộc phát thải/QCVN |
| B06 | Expert Workspace + bộ lọc chung | Expert | P1 | M | Dùng lại UI nền và API catalog |
| B07 | Multi-line Chart và so sánh N tỉnh | Expert | P1 | M | Cùng nguồn/đơn vị/cadence |
| B08 | Box Plot, Histogram, bảng phân vị | Expert | P1 | M | Data aggregation |
| B09 | Year–Month Heatmap và mùa vụ | Expert | P1 | M | Kiểm tra đủ tháng/năm |
| B10 | Scatter + Correlation Matrix | Expert | P1 | M–L | Đồng bộ cặp hợp lệ |
| B11 | Coverage Heatmap / nguồn khả dụng | Expert/Operations | P1 | M | Quality metadata |
| B12 | Difference Map hai kỳ | Expert/Admin | P1 | M | So sánh hai kỳ hợp lệ |
| B13 | Tách Diagnostics thành Operations | Admin | P1 | S–M | Phần lớn UI/API đã có |
| B14 | Public: giải thích AQI và điểm đại diện | Public | P1 | S | Có metadata; nội dung kiểm duyệt |
| B15 | QCVN: làm rõ eligibility / chưa xác định | Tất cả | P1 | S–M | Không tính vượt giả |
| B16 | Thay đổi năm trước với bảng coverage | Admin | P1 | M | Tái dùng comparator |
| B17 | Báo cáo điều hành PDF/HTML | Admin | P2 | M–L | Định nghĩa KPI ổn định |
| B18 | Saved Analyses | Expert | P2 | M | CSDL ứng dụng + ownership |
| B19 | Anomaly Detection | Expert | P2 | M–L | Baseline, MAD, đủ mẫu |
| B20 | Wind Rose | Expert | P2 | M | Kiểm chứng u/v và quy ước gió |
| B21 | Public Favorites | Public | P2 | S | Local storage hoặc account |
| B22 | Bản tin 7/30 ngày | Public | P2 | S–M | Coverage rule |
| B23 | Cảnh báo dữ liệu / hệ thống | Public/Operations | P3 | M–L | Kênh gửi, độ mới, throttling |
| B24 | CAMS vs Observation Validation | Expert | P3 | L | Ghép cặp trạm/grid, nồng độ thật |
| B25 | QCVN actual exceedances | Expert/Admin | P3 | L | Điều kiện pháp lý/kỹ thuật đạt |
| B26 | Spatial mapping phát thải | Expert/Admin | P3 | L | Đơn vị/tọa độ/vùng |
| B27 | Đối chiếu phát thải – nồng độ | Expert/Admin | P3 | L | Không suy quan hệ nhân quả |
| B28 | Phân quyền Leader / Operator riêng | Admin | P2 | M | Có thể sau MVP 3 vai trò |
| B29 | Quy trình duyệt insight/báo cáo | Expert/Admin | P3 | L | Có thể không thuộc đồ án |

*Ước lượng S/M/L chỉ dùng để so sánh tương đối, **không phải số ngày thực hiện hay cam kết tiến độ**.*

## 13.3. Phân kỳ triển khai

### Giai đoạn 0 – Chuẩn hóa nền tảng chức năng

**Đầu ra bắt buộc:** Role-based authentication, route/API protection, catalog dữ liệu dùng cho web, response metadata/quality nhất quán, error/empty states rõ ràng.

**Không nên làm:** Công bố `/expert` hoặc `/admin` đã phân quyền khi API backend vẫn truy cập công khai.

### Giai đoạn 1 – Expert MVP và Admin Priority

**Expert MVP:** Workspace, multi-series trend, bảng phân vị, Box Plot, Year–Month Heatmap, Scatter/Correlation, Coverage panel, Difference Map, export CSV/SVG + metadata.

**Admin:** Priority Areas đơn tiêu chí có giải thích, so hai kỳ, tách module Operations.

**Public:** Thêm giải thích AQI, thống nhất nhãn nguồn và dữ liệu cũ/thiếu.

**Kết quả demo mong muốn:** Có thể trả lời năm câu hỏi phân tích thật bằng dữ liệu hiện có và chứng minh từng kết quả từ API.

### Giai đoạn 2 – Hoàn thiện quy trình người dùng

**Expert:** Lưu phiên, anomaly detection, wind analysis khi phương pháp đã được kiểm chứng, xuất báo cáo.  
**Admin:** Báo cáo điều hành, insight theo quy tắc, danh sách theo dõi.  
**Public:** Yêu thích, bản tin hồi cứu, so sánh 2 địa phương trực quan hơn.

### Giai đoạn 3 – Nghiên cứu có điều kiện

Validation model–observation, QCVN exceedance thật, emission map, correlation phát thải–ô nhiễm, cảnh báo nâng cao. Chỉ triển khai khi đạt **data readiness gate** riêng cho từng chủ đề.

## 13.4. Data readiness gate trước mỗi chức năng khó

| Gate | Câu hỏi phải trả lời “Có” trước khi bật kết quả | Liên quan |
|---|---|---|
| R01 | Các chuỗi có cùng đại lượng/đơn vị đã được xác minh? | Tương quan chéo nguồn, validation |
| R02 | Không gian trạm/grid/tỉnh có mapping phù hợp? | Validation, phát thải theo tỉnh |
| R03 | Có đủ dữ liệu giao nhau về thời gian và cadence? | Correlation, model comparison |
| R04 | Độ phủ, n hợp lệ và thời kỳ kỳ vọng có định nghĩa? | Tất cả phân tích |
| R05 | Đơn vị phát thải đã xác minh theo từng series? | Emissions maps/ratio |
| R06 | Nguồn/kỳ trung bình/thể tích tham chiếu và chuẩn phù hợp? | QCVN |
| R07 | Phương pháp đã viết, test, có phiên bản? | Priority score, anomaly, report |
| R08 | UI có trạng thái `không đủ điều kiện` rõ ràng? | Tất cả tính năng chuyên sâu |

## 13.5. Phạm vi đồ án tối thiểu nhưng đủ nổi bật

Nếu cần kiểm soát khối lượng thực hiện, bộ tính năng **nên cam kết**:

1. Xác thực và phân quyền `guest/expert/admin` ở Backend.
2. Public giữ Live/Historical, thêm giải thích AQI và trải nghiệm tra cứu dễ dùng.
3. Expert có **6 nhóm chức năng thực chạy:** nhiều chuỗi thời gian, thống kê phân bố, mùa vụ, tương quan, so sánh không gian, kiểm tra độ phủ/metadata.
4. Admin có **khu vực ưu tiên với dữ liệu thật**, so sánh giai đoạn và báo cáo đơn giản.
5. Không có kết luận vượt QCVN hoặc validation mô hình thiếu căn cứ.
6. Chứng minh 3 kịch bản phân tích tương ứng ba vai trò trên dữ liệu thực, không dùng mock production.

Bộ này tạo khác biệt nghiệp vụ rõ mà không phụ thuộc quá nhiều vào dữ liệu mới.

# 14. TIÊU CHÍ NGHIỆM THU VÀ KỊCH BẢN KIỂM THỬ

## 14.1. Kiểm thử theo vai trò (authorization acceptance tests)

| Test ID | Kịch bản | Kết quả mong đợi |
|---|---|---|
| AUTH-01 | Khách truy cập `/user` | Xem được dữ liệu Public nếu nguồn khả dụng |
| AUTH-02 | Khách truy cập `/expert` | Chuyển tới login hoặc thông báo xác thực; không lộ dữ liệu riêng |
| AUTH-03 | Khách gọi trực tiếp API `/api/expert/*` | `401` nếu chưa xác thực, `403` nếu không đủ quyền |
| AUTH-04 | Expert truy cập `/admin` | Bị từ chối nếu không có quyền Admin/Leader |
| AUTH-05 | Expert tự đổi role trong local storage hoặc request body | Không có tác dụng trên quyền backend |
| AUTH-06 | User A đọc/sửa saved analysis của B | Bị từ chối nếu B chưa chia sẻ hợp lệ |
| AUTH-07 | Người bị thu hồi role tiếp tục gọi API đặc quyền | Bị từ chối theo cơ chế thu hồi có hiệu lực đã định |
| AUTH-08 | Logout rồi quay về URL riêng | Không còn truy cập tài nguyên cần phiên hợp lệ |
| AUTH-09 | Access token hết hạn | Có xử lý refresh hợp lệ hoặc yêu cầu đăng nhập lại; không lặp vô hạn |
| AUTH-10 | Người không phải Admin gọi endpoint đổi vai trò | Bị từ chối và có audit event phù hợp |

## 14.2. Kiểm thử dữ liệu và thống kê

| Test ID | Tình huống | Kết quả mong đợi |
|---|---|---|
| DATA-01 | Chuỗi có mốc null | Biểu đồ có gap; mean/n không tính null; không có số 0 giả |
| DATA-02 | Chỉ có một quan sát | Biểu đồ một điểm; không tuyên bố xu hướng |
| DATA-03 | Dữ liệu hai tỉnh khác độ phủ | Coverage thể hiện rõ; áp dụng policy điều kiện so sánh |
| DATA-04 | Kỳ nền bằng 0 | Delta phần trăm là “không xác định” |
| DATA-05 | Một nguồn chỉ có cadence 3 giờ | Không hiện như dữ liệu gốc mỗi giờ nếu chưa có phương pháp xử lý |
| DATA-06 | Hai nguồn khác đơn vị | Chặn phép so sánh hoặc yêu cầu chuẩn hóa hợp lệ |
| DATA-07 | Chọn AOD/total column để tính AQI bề mặt | Không hỗ trợ; giải thích lý do |
| DATA-08 | Tính Pearson trên chuỗi hằng | Không tính/đưa cảnh báo, tránh NaN/Infinity hiển thị |
| DATA-09 | Thống kê phân vị với n thấp | Thể hiện n và cảnh báo phương pháp; ẩn loại biểu đồ cần mẫu đủ |
| DATA-10 | Nguồn đã hết hạn cập nhật | Hiển thị stale + mốc; không lặng lẽ coi là hiện tại |
| DATA-11 | Mốc thời gian UTC và giờ Việt Nam qua ngày | Nhóm ngày/tháng đúng timezone được chọn |
| DATA-12 | Người dùng đổi bộ lọc sau khi có kết quả | Hiển thị đúng trạng thái đang chỉnh/đã áp dụng, không trộn KPI mới với chart cũ |

## 14.3. Kiểm thử nghiệp vụ Expert

| Test ID | Kịch bản | Kết quả mong đợi |
|---|---|---|
| EXP-01 | Chọn 5 tỉnh cùng PM2.5/cadence | 5 series và bảng số đúng nguồn/time range |
| EXP-02 | Chọn 2 biến khác đơn vị | Small multiples / giải thích; không ghép trục gây hiểu sai |
| EXP-03 | Year–Month có tháng không dữ liệu | Ô trống/neutral; không bị tô như giá trị 0 |
| EXP-04 | Correlation cần 2 biến nhưng không có cặp đồng thời | Không sinh hệ số; chỉ rõ thiếu paired data |
| EXP-05 | Bấm ô correlation matrix | Mở scatter đúng hai biến, cùng n và hệ số |
| EXP-06 | Difference Map với kỳ A đủ, kỳ B thiếu ở một tỉnh | Tỉnh đó được đánh dấu thiếu thay vì delta bằng âm A |
| EXP-07 | Anomaly với baseline quá ít | Không gắn cờ bất thường; giải thích n không đạt |
| EXP-08 | Model vs observed dùng AQI thay nồng độ | Bị chặn nếu không có phép tương thích chứng minh được |
| EXP-09 | Saved analysis cập nhật query sau khi load | Không âm thầm ghi đè cấu hình cũ; có nút lưu thay đổi |
| EXP-10 | Xuất chart và CSV | Khớp filter, timezone, unit, method và số mẫu của UI |

## 14.4. Kiểm thử nghiệp vụ Admin

| Test ID | Kịch bản | Kết quả mong đợi |
|---|---|---|
| ADM-01 | Bảng Priority Areas hiện chưa có dữ liệu hợp lệ | Hiển thị empty state với lý do; không chế tạo danh sách |
| ADM-02 | Có dữ liệu tỉnh đủ phủ | Xếp hạng theo giá trị gốc và quy tắc tie-break rõ |
| ADM-03 | Tỉnh thiếu coverage | Tách `không đủ điều kiện`; không tự coi giá trị thấp |
| ADM-04 | Thay trọng số priority score (nếu có) | Điểm và thứ hạng cập nhật; phương pháp/trọng số hiển thị |
| ADM-05 | QCVN API trả `null` số vượt | UI “Chưa xác định”; không hiển thị 0 |
| ADM-06 | Climate TRACE thiếu đơn vị đã xác minh | Không hiện “tấn” hoặc “CO₂e” tùy tiện |
| ADM-07 | Chọn ngành phát thải | KPI quốc gia không bị cộng lặp ngành/phân ngành |
| ADM-08 | Tạo báo cáo cùng bộ lọc dashboard | KPI, kỳ, nguồn và metadata khớp số liệu hiển thị |
| ADM-09 | Provider bị stale | Operations hiển thị đúng tuổi cache và thời điểm cuối |
| ADM-10 | Operator thử đổi role | Bị backend từ chối |

## 14.5. Kiểm thử giao diện và khả năng tiếp cận

- [ ] Các màn hình Public dùng được trên điện thoại phổ biến; bản đồ không chặn toàn bộ thao tác cuộn trang.
- [ ] Trên tablet, panel bộ lọc có thể đóng/mở, không che toàn bộ biểu đồ chính.
- [ ] Biểu đồ có table view hoặc dữ liệu để người không dùng chuột vẫn kiểm tra được.
- [ ] Không sử dụng màu sắc là cách phân biệt duy nhất giữa `missing/invalid/stale/valid`.
- [ ] Có trạng thái loading, empty, partial, error và retry.
- [ ] Giữ đúng thời gian và lựa chọn khi chuyển giữa các trang có liên quan, hoặc giải thích khi phạm vi không khả dụng.
- [ ] File xuất tiếng Việt/Unicode đúng encoding; tiêu đề, đơn vị và metadata không mất ký tự.
- [ ] Chart và bảng không đưa `NaN`, `Infinity`, `undefined` thành số liệu thật.
- [ ] Có nhãn nguồn dữ liệu dễ tìm, không bị ẩn trong tooltip duy nhất.
- [ ] Bộ lọc URL không chứa access token, mật khẩu hay thông tin phiên nhạy cảm.

## 14.6. Kiểm thử hiệu năng và tải

- Với một khoảng thời gian rất dài, API có cơ chế giới hạn số series/điểm/độ phân giải, hoặc yêu cầu tổng hợp trước.
- Query phân tích cần timeout và thông báo lỗi kiểm soát được; không làm treo trình duyệt vô hạn.
- Đổi bộ lọc nhanh phải hủy/bỏ qua response cũ để không ghi đè kết quả mới.
- Dùng lazy loading cho module nặng (map, correlation matrix, xuất báo cáo).
- Export lớn phải có cơ chế xử lý kích thước hoặc chia trang rõ ràng.
- Định lượng mục tiêu thời gian đáp ứng cần benchmark trên dữ liệu và hạ tầng thật; **không đặt SLA tùy ý trong tài liệu này**.

# 15. RỦI RO, GIỚI HẠN VÀ NHỮNG ĐIỀU KHÔNG NÊN TUYÊN BỐ

## 15.1. Ma trận rủi ro

| Rủi ro | Mức ảnh hưởng | Dấu hiệu | Biện pháp |
|---|---|---|---|
| Lẫn AQI và nồng độ | Cao | Chart tổng hợp nhiều đại lượng không tương thích | Metric catalog, unit/type validation |
| Hiểu dữ liệu model là đo trạm | Cao | Bản đồ không ghi nguồn/hỗ trợ không gian | Nhãn source và spatial support bắt buộc |
| Đánh giá QCVN khi chưa đủ điều kiện | Rất cao | UI gán `null → 0`, tuyên bố “đạt chuẩn” | Eligibility gate, test ADM-05 |
| Nhầm nguyên nhân với tương quan | Cao | Từ correlation r suy ra phát thải gây ô nhiễm | Cảnh báo diễn giải, peer review phương pháp |
| Xếp hạng tỉnh thiếu mẫu | Cao | Khu vực ít dữ liệu bị xếp rất tốt | Coverage threshold, nhóm ineligible |
| Phát thải sai đơn vị | Cao | UI tự thêm “tấn” dù chưa xác minh | Data dictionary, unit verification |
| Cộng chồng dữ liệu phát thải | Cao | Tổng quốc gia + ngành + phân ngành trong một tổng | Quy tắc cấp aggregate |
| Không bảo vệ API Admin | Rất cao | Có thể gọi endpoint admin không đăng nhập | Server-side RBAC và audit |
| Sai múi giờ nhóm ngày | Trung bình/cao | Lịch AQI lệch ngày | UTC storage, timezone render policy |
| Tự nội suy thiếu dữ liệu | Cao | Đường chart liền mạch qua gap | Missing policy explicit, quality chart |
| Kết quả report không tái lập | Trung bình | Cùng tên báo cáo nhưng KPI thay đổi | Lưu filters, publication/method version |
| Quá tải scope đồ án | Cao | Dồn nhiều mô hình mới vào MVP | Phase P0/P1 trước, P3 khi đủ dữ liệu |

## 15.2. Những tuyên bố phải tránh trên giao diện / báo cáo

**Không nên viết:**

- “AQI trung bình tỉnh từ API Ninjas” nếu đây chỉ là điểm đại diện.
- “Tất cả tỉnh có chất lượng không khí tốt” khi dữ liệu thiếu.
- “Không có ngày vượt QCVN” khi các cửa sổ hiện không đủ điều kiện đánh giá.
- “CAMS đo được nồng độ tại trạm X” nếu đó là mô hình/grid được lấy mẫu gần trạm.
- “Nhiệt độ làm tăng PM2.5” chỉ dựa trên scatter/correlation.
- “Ngành X gây ra Y% PM2.5 của tỉnh” chỉ dựa trên thống kê phát thải và nồng độ.
- “Đã xác nhận đơn vị tấn” khi dataset chưa có chứng cứ.
- “Hiệu quả chính sách cải thiện X%” khi chỉ mới so sánh hai năm mà không phân tích các yếu tố khác.
- “Admin được bảo mật” nếu chỉ ẩn nút trên frontend.

**Nên viết thay bằng:** “Giá trị tại điểm đại diện”, “Không đủ dữ liệu để đánh giá”, “Nồng độ mô hình/ước tính”, “Có mối liên hệ thống kê trong tập mẫu đã chọn”, “Biến động theo thời gian”, “Phân tích khám phá”, “Chỉ số ưu tiên theo các tiêu chí công bố”.

## 15.3. Những tính năng không nên đưa vào MVP

- **Dự báo 24/48/72 giờ** nếu chưa có mô hình dự báo và dữ liệu kiểm định độc lập.
- **Mô phỏng tác động giảm phát thải** nếu thiếu mô hình vận chuyển hóa học/khí quyển phù hợp.
- **Truy nguyên nguồn ô nhiễm theo ngành** chỉ từ correlation giữa nồng độ và tổng phát thải.
- **Xác nhận vi phạm pháp luật** khi QCVN eligibility chưa đạt.
- **Đánh giá nhân quả của chính sách** khi chưa có thiết kế đánh giá tác động.
- **Bản đồ phát thải tỉnh định lượng** trước khi đơn vị và mapping được xác minh.
- **Chatbot tư vấn sức khỏe cá nhân** như một tính năng cốt lõi khi chưa có quy trình nội dung và trách nhiệm rõ ràng.

Các tính năng này có thể là hướng phát triển sau nhưng không giúp tăng chất lượng học thuật nếu kết quả thiếu căn cứ.

# 16. BỘ CHỈ SỐ ĐÁNH GIÁ MỨC HOÀN THIỆN WEBSITE

## 16.1. Chỉ số kỹ thuật chức năng

| Nhóm | Chỉ số | Cách đo / điều kiện |
|---|---|---|
| Functional coverage | Tỷ lệ use case đã qua nghiệm thu | Số use case pass / tổng use case MVP |
| Data truthfulness | Số trường hợp `null → 0` không có căn cứ | Mục tiêu: 0 trường hợp |
| Access control | Tỷ lệ endpoint đặc quyền có test 401/403 | Mục tiêu: 100% trong scope |
| Data transparency | Tỷ lệ biểu đồ có source/unit/time/method | Có checklist rõ cho chart |
| Export completeness | Tỷ lệ export khớp filter và metadata | So sánh tự động hoặc manual test |
| Error resilience | Số module có empty/stale/error handling | Tất cả module MVP |
| API consistency | Sai khác KPI cùng phương pháp giữa các màn hình | Mục tiêu: không sai khác ngoài rounding hiển thị |
| Scientific readiness | Số phân tích có documented assumptions + edge cases | Đủ trước khi phát hành mỗi module |

## 16.2. Chỉ số giá trị theo nhóm người dùng

- **Public:** Tìm được tỉnh và hiểu nguồn/độ mới; tỷ lệ tác vụ tra cứu hoàn thành; số bước để tới chi tiết.
- **Expert:** Số loại phân tích thực sự có dữ liệu chạy; khả năng lặp lại một phân tích; tỷ lệ xuất kết quả đầy đủ metadata; mức độ đa dạng câu hỏi trả lời được.
- **Leadership:** Tỷ lệ tỉnh xếp hạng có chứng cứ; khả năng tìm vùng ưu tiên và theo dõi biến động; báo cáo nhất quán dashboard.
- **Operations:** Thời gian phát hiện và xác định nguồn dữ liệu lỗi; tỷ lệ sự kiện có lý do/trạng thái.

## 16.3. Ba demo nên chuẩn bị khi bảo vệ đồ án

**Demo 1 – Public (theo dõi):** Tra cứu một tỉnh → xem Live, nguồn và độ mới → xem lịch sử → giải thích khác biệt trạm/điểm đại diện.

**Demo 2 – Expert (phân tích):** Chọn PM2.5 nhiều tỉnh trong nhiều năm → Year–Month Heatmap → Box Plot → Correlation với biến khí tượng → xuất CSV + SVG → mô tả giới hạn thống kê.

**Demo 3 – Leadership (ra quyết định):** Chọn một năm → xem top tỉnh theo tiêu chí công bố → mở Difference Map năm trước → xem lý do và độ phủ → xuất báo cáo điều hành.

Nếu cả ba demo chạy được bằng **dữ liệu thật có nguồn/đơn vị/phương pháp**, sản phẩm sẽ thể hiện rõ giá trị hơn một dashboard có nhiều biểu đồ nhưng không có luồng nghiệp vụ.

# 17. DANH SÁCH CÔNG VIỆC CÓ THỂ GIAO CHO NHÓM PHÁT TRIỂN

## 17.1. Epic 01 – Authentication & RBAC

- [x] Chốt mô hình vai trò tối thiểu `user` / `expert` / `admin` và ma trận quyền.
- [x] Thiết kế trang Login, Signup và luồng Logout; trang Session Expired riêng chưa có.
- [x] Tích hợp Supabase Auth và bảng `public.profiles`.
- [x] Xác minh access token qua Supabase Auth; tra profile và authorization theo endpoint Admin.
- [x] Bổ sung route guard đồng thời giữ backend enforcement cho API đặc quyền.
- [x] Bổ sung test dependency quyền khách/Expert/Admin; kiểm thử tích hợp Supabase thật còn lại.
- [ ] Ghi audit thay đổi quyền và sự kiện quan trọng.

**Definition of Done:** Không có API Expert/Admin truy cập trái quyền; có test tự động cho các ca từ AUTH-01 đến AUTH-10.

## 17.2. Epic 02 – Shared Analysis Foundation

- [ ] Trích xuất catalog metrics/sources/units/cadences từ API đã công bố.
- [ ] Xác định key đồng bộ không gian/thời gian cho các chuỗi.
- [ ] Chuẩn hóa các trạng thái missing/invalid/stale/ineligible.
- [ ] Định nghĩa calculation policy cho mean, median, percentiles, coverage.
- [ ] Hỗ trợ truy vấn nhiều series theo filter chung.
- [ ] Chuẩn hóa chart wrapper tooltip/legend/export/metadata.
- [ ] Unit tests với dataset nhỏ có expected values tính độc lập.

**Definition of Done:** Các module Expert mới có thể tái dùng chung metadata, bộ lọc, quality và chart conventions.

## 17.3. Epic 03 – Expert Analytics MVP

- [ ] Trang `/expert` + menu.
- [ ] Bộ lọc nhiều tỉnh, chất, nguồn, thời gian và độ phân giải.
- [ ] Multi-line + bảng series.
- [ ] Box Plot / Histogram + bảng thống kê.
- [ ] Year–Month Heatmap + Monthly Box Plot.
- [ ] Scatter Plot + Correlation Matrix có paired sample count.
- [ ] Difference Map + bảng delta và coverage.
- [ ] Coverage panel + giải thích không khả dụng.
- [ ] CSV/SVG export cùng phương pháp và metadata.

**Definition of Done:** Có ít nhất 5 câu hỏi phân tích có dữ liệu thực để kiểm thử, và các ca EXP-01–EXP-06, EXP-10 đạt.

## 17.4. Epic 04 – Leadership Decision Support

- [ ] Tách trang điều hành khỏi chẩn đoán vận hành.
- [ ] Kiểm thử Priority Areas với timeline và publication CAMS thực; xác nhận kết quả, cadence và hiệu năng.
- [ ] Bảng căn cứ từng tỉnh và coverage.
- [ ] So sánh hai kỳ, delta map, change ranking.
- [ ] Rà soát nhãn đơn vị và cấp tổng hợp Emissions.
- [ ] Báo cáo HTML/PDF theo kỳ, metadata và nguồn.
- [ ] Kiểm thử trường hợp thiếu dữ liệu/QCVN null.

**Definition of Done:** Leader xác định được vùng đáng chú ý, giải thích được căn cứ và xuất được bản tổng hợp không bịa kết quả.

## 17.5. Epic 05 – Public Usability

- [ ] Trang giải thích AQI/nguồn/điểm đại diện.
- [ ] Tối ưu tra cứu tỉnh/trạm ở mobile.
- [ ] Gắn nhãn nguồn và độ mới rõ trong thẻ AQI.
- [ ] Tối ưu preset 7/30 ngày và empty states.
- [ ] Tạo nút chia sẻ liên kết bộ lọc.
- [ ] Kiểm thử bàn phím và bảng thay thế cho biểu đồ.

**Definition of Done:** Người dùng không cần hiểu metadata kỹ thuật vẫn nắm được giá trị, thời gian, nguồn và giới hạn.

## 17.6. Epic 06 – Data-dependent Research Modules

- [ ] Kiểm tra overlap của chuỗi trạm và mô hình, nồng độ/đơn vị.
- [ ] Xây bộ ghép cặp và kiểm chứng MAE/RMSE/Bias.
- [ ] Xác minh điều kiện QCVN trước khi bật tính exceedance.
- [ ] Xác minh đơn vị Climate TRACE và mapping địa lý.
- [ ] Xây anomaly baseline sau khi thống nhất quy tắc thống kê.
- [ ] Tách rõ exploratory results và kết luận có thể công bố.

**Definition of Done:** Từng module phải vượt data readiness gate, có tài liệu phương pháp, test và giới hạn trước khi gắn vào sản phẩm.

# 18. PHỤ LỤC

## 18.1. Ma trận đối chiếu chức năng đã có – đề xuất – nhóm sử dụng

| Nhóm tính năng | Đã có theo bản kiểm kê | Cần bổ sung | Public | Expert | Admin |
|---|---|---|:---:|:---:|:---:|
| Theo dõi AQI Live | Có | Diễn giải, mobile, favorites | Chính | Tham khảo | Bối cảnh |
| Lịch sử tỉnh | Có | Multi-series / kỳ so sánh nâng cao | Cơ bản | Chuyên sâu | Tổng hợp |
| Bản đồ tỉnh | Có | Difference Map | Chính | Chính | Chính |
| Lịch AQI | Có | Seasonal Heatmap nhiều năm | Cơ bản | Chính | Tham khảo |
| Xu hướng Line | Có | Rolling average, small multiples | Cơ bản | Chính | Tổng hợp |
| Thống kê phân bố | Một phần | Median, quantiles, histogram, boxplot | Không trọng tâm | Chính | Tóm tắt |
| Tương quan biến | Chưa ghi nhận | Correlation Matrix, Scatter, lag | Không | Chính | Insight có điều kiện |
| Khí tượng | Có metric | Phân tích tương quan, Wind Rose | Thông tin phụ | Chính | Không trọng tâm |
| Đánh giá CAMS vs trạm | Chưa ghi nhận | Paired validation | Không | Có điều kiện | Không trọng tâm |
| Phát hiện bất thường | Chưa ghi nhận | Baseline + anomaly flags | Bản tin có điều kiện | Chính | Tóm tắt |
| QCVN | Có eligibility | Đánh giá vượt hợp lệ khi có dữ liệu | Giải thích | Phân tích | Tổng hợp |
| Phát thải | Có Admin Emissions | Đơn vị, mapping, bản đồ | Không trọng tâm | Khám phá | Chính |
| Ưu tiên tỉnh | UI và endpoint năm đã triển khai, chưa xác minh Trino thật | Kiểm thử publication thật và bản đồ WHO | Không | Chứng cứ | Chính |
| Báo cáo | Có export CSV/SVG | Báo cáo nghiên cứu/điều hành | Chia sẻ | Chính | Chính |
| Đăng nhập / Role | Có Supabase Auth và RBAC | Kiểm thử tích hợp và quản lý tài khoản | Không bắt buộc | Bắt buộc | Bắt buộc |
| Chẩn đoán provider/cache | Có trong Admin và `/admin/operations` | Cảnh báo nâng cao | Chỉ báo đơn giản | Quality context | Ops |
| Lưu phiên phân tích | Không | Saved analyses | Favorites đơn giản | Chính | Tùy chọn |

## 18.2. Cấu trúc tài liệu kỹ thuật nên tách khi bắt tay lập trình

Tài liệu hiện tại là **đặc tả chức năng tổng thể**. Nếu triển khai trên repository, nên tách thêm các tài liệu ngắn để kiểm soát thay đổi:

```text
docs/
  web/
    WEB_FEATURE_INVENTORY.md        # Hiện trạng xác minh từ code
    WEB_FUNCTIONAL_BLUEPRINT.md     # Đặc tả định hướng ba vai trò
    WEB_ROLE_PERMISSION_MATRIX.md   # Quyền route/API
    WEB_ANALYTICS_METHODS.md        # Phương pháp thống kê và điều kiện
    WEB_DATA_COMPATIBILITY.md       # Định nghĩa nguồn/đơn vị/ghép cặp
    WEB_API_CONTRACT.md             # Schema request/response
    WEB_ACCEPTANCE_TESTS.md         # Ca nghiệm thu
    WEB_IMPLEMENTATION_BACKLOG.md   # Ưu tiên và tiến độ thực tế
```

Đây là **gợi ý cấu trúc**, không tuyên bố các file này đã tồn tại. Nếu muốn giữ một file `.md` duy nhất thì tài liệu này đủ làm bản gốc, và các mục trên có thể sinh ra sau khi nhóm chốt scope.

## 18.3. Từ điển thuật ngữ

| Thuật ngữ | Diễn giải ngắn |
|---|---|
| Public | Khu vực công khai cho người dùng thông thường |
| Expert | Khu vực phân tích chuyên sâu, yêu cầu quyền đăng nhập |
| Leadership | Khu vực điều hành cho người ra quyết định |
| Operations | Khu vực giám sát hoạt động và chất lượng nguồn dữ liệu |
| AQI | Chỉ số chất lượng không khí theo phương pháp/hệ phân loại xác định |
| IAQI | Chỉ số thành phần theo chất ô nhiễm |
| Concentration | Nồng độ chất trong không khí, có đơn vị và kỳ trung bình |
| Spatial support | Không gian mà giá trị đại diện: trạm, điểm, ô lưới, tỉnh... |
| Cadence | Nhịp thời gian của bản ghi (giờ, 3 giờ, ngày, tháng...) |
| Coverage | Tỷ lệ số mẫu hợp lệ trên mẫu kỳ vọng theo một định nghĩa |
| Validity / Eligibility | Tính hợp lệ của mẫu / điều kiện đủ để chạy phép đánh giá |
| Stale | Dữ liệu cũ so với tiêu chí độ mới của nguồn |
| Null | Thiếu/chưa có giá trị; không tự đồng nghĩa bằng 0 |
| Median | Trung vị, giá trị phân vị 50% |
| Percentile / Quantile | Phân vị của phân bố quan sát |
| IQR | Khoảng phân vị P75 – P25 |
| Correlation | Mức độ liên hệ thống kê; không tự chứng minh nhân quả |
| Rolling Average | Trung bình trên một cửa sổ dịch chuyển theo thời gian |
| Baseline | Mức tham chiếu lịch sử dùng so sánh hoặc phát hiện bất thường |
| Anomaly | Giá trị/giai đoạn khác biệt theo tiêu chí thống kê đã nêu |
| Model Validation | Đối chiếu mô hình với dữ liệu quan trắc có thể so sánh |
| Bias / MAE / RMSE | Các thước đo sai số giữa mô hình và quan trắc |
| Difference Map | Bản đồ thể hiện chênh lệch của hai kỳ/phạm vi |
| Priority Areas | Danh sách vùng ưu tiên theo tiêu chí được công bố |
| RBAC | Kiểm soát quyền theo vai trò người dùng |
| Metadata | Thông tin về nguồn, phương pháp, đơn vị, thời gian, chất lượng |
| QCVN eligibility | Điều kiện để dữ liệu được phép dùng đối chiếu quy chuẩn cụ thể |

## 18.4. Câu hỏi cần chốt khi bắt đầu thực hiện (không cản trở bản đặc tả này)

1. **Dữ liệu Expert thực tế có sẵn đến năm nào và theo cadence nào** cho từng chất/tỉnh? Kiểm tra từ API/catalog chứ không dựa vào tên file dữ liệu thô.
2. `PollutionAnalytics` và `/api/dashboard/analytics` chưa gắn route đã hỗ trợ phép phân tích gì, dùng lại được bao nhiêu?
3. Tài khoản Expert được cấp bởi Admin hay cho tự đăng ký? Nếu tự đăng ký, ai duyệt cấp role `expert`?
4. Admin chỉ có một vai trò hay cần tách `leader` và `operator` ngay giai đoạn đầu?
5. Độ phủ tối thiểu, cách xử lý mẫu thiếu, phương pháp phân vị và so sánh cần được chốt thống nhất cho từng module.
6. Có dữ liệu nồng độ trạm và grid CAMS thực sự trùng thời điểm, cùng đơn vị để chạy validation hay không?
7. Có đủ metadata để xác minh QCVN chưa? Nếu không, chỉ giữ phần eligibility.
8. Đơn vị phát thải Climate TRACE và vị trí nguồn đã được chứng thực tới đâu?
9. Mục tiêu sản phẩm là dùng nội bộ khi bảo vệ đồ án hay triển khai cho nhiều người dùng thật? Điều này quyết định phạm vi cảnh báo, đăng ký và vận hành.
10. Báo cáo PDF có cần một biểu mẫu được nhà trường/đơn vị quản lý chấp thuận hay chỉ cần bản xuất trình bày kỹ thuật?

## 18.5. Kết luận đề xuất

Phương án phù hợp nhất với hiện trạng của CLKK là **giữ nguyên nền tảng theo dõi dữ liệu, tách thành ba trải nghiệm đúng mục tiêu và phát triển chiều sâu khoa học trước khi mở rộng thêm nguồn**.

- **Public:** Dễ tra cứu, dễ hiểu, minh bạch về độ mới và nguồn.
- **Expert:** Mạnh về chuỗi thời gian, phân bố, mùa vụ, tương quan, biến động không gian và chất lượng dữ liệu; có workspace và khả năng xuất kết quả tái lập.
- **Leadership/Admin:** Có thứ tự ưu tiên tỉnh dựa trên tiêu chí được giải thích, so sánh giai đoạn, tổng hợp phát thải và báo cáo; chức năng kỹ thuật đưa về Operations.

**Thứ tự ưu tiên cốt lõi:** (1) Authentication + quyền API; (2) chuẩn hóa metadata/quality; (3) Expert MVP gồm 6 nhóm phân tích; (4) Priority Areas có dữ liệu thật; (5) báo cáo và tiện ích cá nhân; (6) các phân tích phụ thuộc kiểm chứng QCVN, quan trắc–mô hình, phát thải.

> **Chốt phạm vi:** Một website có ba vai trò rõ ràng, các kết quả có nguồn/đơn vị/độ phủ và các phép phân tích được kiểm chứng sẽ có giá trị kỹ thuật, khoa học và sử dụng cao hơn việc chỉ tăng số lượng KPI hoặc biểu đồ mà thiếu câu hỏi nghiệp vụ và điều kiện dữ liệu.

---

**Nguồn biên soạn:** Bản *Kiểm kê chức năng ứng dụng web* do người dùng cung cấp (hiện trạng repository ghi ngày 06/11/2026) và phương án đề xuất phát triển chức năng được xây dựng dựa trên nội dung cuộc trao đổi. Mọi chức năng mới trong tài liệu đều được đánh dấu `ĐỀ XUẤT` hoặc `ĐIỀU KIỆN`; cần đối chiếu repository và API thực tế trước khi chuyển thành cam kết triển khai.
