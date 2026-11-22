# Đơn vị nguồn và trạng thái xác minh

Tài liệu [Climate TRACE v5.12.0](https://media.climatetrace.org/about_the_data_latest_b6e7b8d419.pdf) ghi lượng phát thải theo **metric tonnes (`t`)**. [API Ninjas Air Quality API](https://api-ninjas.com/api/airquality) ghi cả sáu trường `concentration` là **µg/m³**. [Hướng dẫn công bố dữ liệu WAQI](https://aqicn.org/publishingdata/) đưa ra bộ đơn vị khí tượng trong ví dụ feed; phản hồi API Live ở dự án này không có trường đơn vị cho từng giá trị thời tiết.

## Trường gốc và trạng thái đơn vị

| Nguồn | Trường trong file/payload gốc | Đơn vị gốc ghi nhận trong codebase | Đường nạp |
| --- | --- | --- | --- |
| Climate TRACE CSV cấp tổng/ngành/phân ngành | `emissionsQuantity` | Tài liệu Climate TRACE: **`t`** cho lượng phát thải. CSV tại workspace không có cột đơn vị hoặc mã phiên bản phát hành; đây là đơn vị **tham chiếu**, chưa xác minh cho bản CSV cụ thể. | Ép kiểu số sang Silver `emission_aggregate.emission_quantity_native`, rồi `emission.quantity` và Gold `fact_emission.quantity` theo cùng cấp và kỳ. Không chuyển đổi đơn vị. |
| Climate TRACE CSV cấp nguồn/vùng tổng hợp | `annual_emissions_quantity` | Tài liệu Climate TRACE: **`t`** cho lượng phát thải; tên cột này không trùng tên trong data guide, nên vẫn cần đối chiếu schema của bản CSV cụ thể. | Ép kiểu số sang Silver `emission_source_observation.emission_quantity_native`, rồi `emission.quantity` và Gold `fact_emission.quantity`. Không chuyển đổi đơn vị. |
| WAQI JSON | `data.iaqi.t.v`, `h.v`, `p.v`, `w.v`, `wd.v` | Ví dụ feed WAQI lần lượt nêu **°C, %, hPa, m/s, °**; payload API không mang đơn vị nên đây chỉ là **ứng viên tham chiếu**. | Live đọc trực tiếp qua `waqi_readings`; lakehouse giữ ở `native_value` của `weather_t`, `weather_h`, `weather_p`, `weather_w`, `weather_wd`, với `native_unit = NULL`. |
| API Ninjas JSON đã lưu | `PM2.5.concentration`, `PM10.concentration`, `CO.concentration`, `NO2.concentration`, `SO2.concentration`, `O3.concentration` | Tài liệu `/v1/airquality`: **µg/m³** cho cả sáu chất; payload mẫu không có khóa `unit`. | Đường nạp mới lưu `value` và `native_value` bằng số gốc, `unit`/`native_unit = µg/m³`; không chuyển đổi số. Bản đã publish trước khi sửa cần nạp/công bố lại. |

Silver Climate TRACE ghi `emission_quantity_standard = NULL`; hai đường nạp hiện hành trong `spark/jobs/lakehouse/sources.py` và `spark/jobs/lakehouse/legacy_emissions.py` đều đặt `emission.unit = NULL`, `unit_status = unverified`. Gold `fact_emission` giữ nguyên `quantity`, `unit` và `unit_status`. Giao diện admin dùng nhãn **`t <chất> (tham chiếu)`** từ tài liệu nhà cung cấp khi API trả `unit = NULL`; nhãn đó không thay đổi metadata Gold. Chưa có bằng chứng phiên bản nguồn cho ba file CSV hiện có, nên không đánh dấu chúng là `source_declared` hoặc `verified`. Trường `gas`, `year`/`data_month`, `aggregation`, `sector`, `subsector`, `source_id` và `source_type` chỉ xác định phạm vi/cấp dữ liệu.

## Phép tính của các trường trên trang admin

Trong bảng dưới, `q` là `fact_emission.quantity` (được API đặt bí danh `quantity_native`). Mỗi phép tổng hợp lọc cùng chất phát thải, loại kỳ, năm và cấp dữ liệu; không cộng chéo cấp tổng/ngành/phân ngành/nguồn.

| Trường API / vị trí hiển thị | Cách tính từ trường gốc | Đơn vị tham chiếu / trạng thái Gold |
| --- | --- | --- |
| `overview.total` · tổng trong các kỳ có dữ liệu | `SUM(q)` của các bản ghi `aggregation_level = totals` thuộc năm đã chọn. `q` đến từ CSV `emissionsQuantity`. | `t <chất>` theo tài liệu; Gold chưa xác minh. |
| `overview.previous_total` · dùng để so sánh, không hiển thị trực tiếp | `SUM(q)` của các bản ghi `totals` ở năm trước. Với kỳ tháng, chỉ lấy đúng các tháng có dữ liệu ở năm đã chọn; thiếu tháng tương ứng thì trả `NULL`. Nguồn gốc vẫn là `emissionsQuantity`. | `t <chất>` theo tài liệu; Gold chưa xác minh. |
| `overview.trend[].quantity` · xu hướng | Lấy trực tiếp từng `q` cấp `totals` theo `period_start`, không cộng các ngành. Nguồn gốc là `emissionsQuantity`. | `t <chất>` theo tài liệu; Gold chưa xác minh. |
| `overview.sectors[].quantity` · ngành cao nhất/biểu đồ ngành | Gom theo `sector`, rồi `SUM(q)` từ các bản ghi `aggregation_level = sectors` trong năm. Nguồn gốc là `emissionsQuantity`. | `t <chất>` theo tài liệu; Gold chưa xác minh. |
| `overview.subsectors[].quantity` · biểu đồ phân ngành | Sau khi chọn `sector`, gom theo `subsector` rồi `SUM(q)` từ các bản ghi `aggregation_level = subsectors` trong năm. Nguồn gốc là `emissionsQuantity`. | `t <chất>` theo tài liệu; Gold chưa xác minh. |
| `sources.maximum` · giá trị lớn nhất trong nhóm | `MAX(q)` của các bản ghi `aggregation_level = source` sau khi lọc chất, năm, loại nguồn, ngành và mã tìm kiếm. Nguồn gốc là `annual_emissions_quantity`. | `t <chất>` theo tài liệu; Gold chưa xác minh. |
| `sources.rows[].quantity` · từng nguồn/vùng tổng hợp và CSV | Lấy trực tiếp từng `q` cấp `source`, không cộng hoặc chuyển đổi. Nguồn gốc là `annual_emissions_quantity`. | `t <chất>` theo tài liệu; Gold chưa xác minh. |
| `/api/gold/native/emissions` → `rows[].value` | Bí danh trực tiếp của `fact_emission.quantity`; nguồn gốc là một trong hai cột CSV tùy `aggregation_level`. | Tài liệu tham chiếu `t <chất>`; API vẫn trả `unit = NULL`. |

Các trường phát thải trên áp dụng cho `co2`, `pm2_5`, `so2`; nhãn lần lượt là `t CO₂`, `t PM2.5`, `t SO₂`. `co2` không phải `co2e_100yr`. `overview.change_percent` được tính bằng `(total - previous_total) / abs(previous_total) × 100` khi đủ dữ liệu so sánh; **đơn vị kết quả là `%`**.

## Trường thời tiết WAQI Live

| Trường hiển thị | Trường gốc | Cách tính/chuyển đổi | Đơn vị ứng viên từ ví dụ feed WAQI |
| --- | --- | --- | --- |
| `weather.t` · nhiệt độ | `data.iaqi.t.v` | Đọc và kiểm tra số hợp lệ; không đổi đơn vị. | °C; payload API chưa xác minh. |
| `weather.h` · độ ẩm | `data.iaqi.h.v` | Đọc và kiểm tra số hợp lệ; không đổi đơn vị. | %; payload API chưa xác minh. |
| `weather.p` · áp suất | `data.iaqi.p.v` | Đọc và kiểm tra số hợp lệ; không đổi đơn vị. | hPa; payload API chưa xác minh. |
| `weather.w` · gió | `data.iaqi.w.v` | Đọc và kiểm tra số hợp lệ; không đổi đơn vị. | m/s; payload API chưa xác minh. |
| `weather.wd` · hướng gió | `data.iaqi.wd.v` | Đọc và kiểm tra số hợp lệ; không đổi đơn vị. | °; payload API chưa xác minh. |

`LiveLocation.weather` là các giá trị trực tiếp, không phải kết quả tính trung bình. Giao diện Live hiện hiển thị số mà không kèm đơn vị. Trong lakehouse, các trường tương ứng có `quality_status = native_unit_unverified`; các giá trị chuẩn hóa và thống kê của chúng bị giữ `NULL`. Khi rà 4.402 payload WAQI có trong workspace, có một giá trị `p = 10,1124`, không phù hợp với cách hiểu hPa thông thường; vì vậy cần xác minh bản ghi/nguồn trạm trước khi gán đơn vị hàng loạt. Không gán đơn vị CAMS cho thời tiết WAQI.

## Trường nồng độ API Ninjas trong lakehouse

Mỗi `native_value` của `concentration_<pollutant>` lấy trực tiếp từ `<tên chất>.concentration` trong JSON nguồn, sau kiểm tra kiểu số. Ánh xạ tên chất là `pm25 → PM2.5`, `pm10 → PM10`, `co → CO`, `no2 → NO2`, `so2 → SO2`, `o3 → O3`. Trong 500 payload có object chất ô nhiễm được rà, các object nồng độ không có khóa `unit`; tài liệu chính thức của `/v1/airquality` xác nhận **µg/m³** cho cả sáu chất, kể cả CO. Đường nạp mới gắn `unit` và `native_unit = µg/m³`, `quality_status = ok` khi giá trị hợp lệ; nếu payload sau này khai báo đơn vị khác, đường nạp từ chối thay vì diễn giải sai. Gold tạo fact nồng độ giờ tương ứng với `unit_verification_status = verified_source_contract`. Dữ liệu đã publish trước thay đổi giữ trạng thái cũ cho đến khi nạp và công bố lại.

**Phân biệt luồng Live:** bộ đọc API Ninjas trong `backend/app/services/live/semantics.py` lấy các cột snapshot `<pollutant>_concentration` và gắn `µg/m³` cho `concentration_native`/`concentration_standard` theo cùng tài liệu nguồn. Bản ghi Gold cũ vẫn giữ trạng thái đã công bố cho tới lần nạp và công bố lại. `overall_aqi` và IAQI thành phần là **chỉ số AQI**; nồng độ CAMS có đơn vị riêng trong [Mô tả dữ liệu](DATA.md).
