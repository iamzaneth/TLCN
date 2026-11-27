# Mô tả dữ liệu

## Nguồn và vị trí

Các đường dẫn dưới đây tương đối với `data/landing/`, trừ nguồn Supabase.
File dữ liệu lớn không nằm trong Git; checkout mới cần được cấp bộ nguồn riêng.

| Nguồn | Vị trí / định dạng | Dữ liệu và độ hạt |
| --- | --- | --- |
| CAMS EAC4 | `CAMS/EAC4/{biến}/{năm}.grib` | Trường mô hình trên lưới, theo thời điểm; 20 biến, các năm 2003–2025 |
| WAQI lịch sử | `waqi/historical/*.csv` | Giá trị AQI thành phần theo trạm/ngày; overall AQI chỉ có khi nguồn cung cấp |
| Climate TRACE | `climate_trace/climate_trace_vietnam/`, CSV | Kiểm kê phát thải theo gas, kỳ, cấp tổng/ngành/phân ngành và nguồn/cơ sở |
| Hành chính | `reference/vietnam_administrative_divisions/`, JSON | Mã, tên và phân cấp đơn vị hành chính |
| Ranh giới | `reference/vietnamese-provinces-database/`, JSON/GeoJSON | Metadata, geometry tỉnh và thành phần đảo |
| WAQI API | Supabase finalized collection runs và Storage `raw-api` | Overall AQI, IAQI và thời tiết native theo trạm, dùng thời điểm quan trắc thực |
| API Ninjas | Supabase finalized collection runs và Storage `raw-api` | Overall AQI, IAQI và giá trị nồng độ native tại điểm yêu cầu, dùng slot thu thập |

Bố cục CAMS hiện tại có 460 tệp năm (20 biến × 23 năm). Khoảng nguồn có sẵn
khác với khoảng đã xử lý/publish; xem catalog API để biết dữ liệu đang phục vụ.
Checkpoint `data/checkpoints/landing-source-checkpoint-no-api.json` được lập
trước lần tách GRIB theo năm, nên số lượng/fingerprint cũ có thể không còn khớp.
Không dùng con số 3.414 file trong checkpoint để mô tả inventory hiện tại.

Raw WAQI/Ninjas API cũ không còn được giữ trong Landing. Daily DAG lấy dữ liệu
đã finalized từ Supabase; không đảm bảo khôi phục được lịch sử API đã xóa.

## Biến CAMS và đơn vị

| Nhóm | Metric chuẩn hóa | Ý nghĩa / đơn vị sau chuyển đổi đã xác minh |
| --- | --- | --- |
| Bụi | `pm1`, `pm2p5`, `pm10` | Nồng độ khối lượng, µg/m³ |
| Khí | `co`, `no2`, `so2`, `o3` | Nồng độ, µg/m³, chuyển từ kg/kg bằng mật độ không khí ẩm tại mức L60 đã xác minh |
| Cột khí | `co_column`, `no2_column`, `so2_column`, `o3_column` | Khối lượng trên diện tích, mg/m² |
| Nhiệt độ | `t2m`, `d2m`, `t_model` | Nhiệt độ 2 m, điểm sương và mức mô hình, °C |
| Áp suất | `sp`, `mslp` | Áp suất bề mặt/mực biển, hPa |
| Độ ẩm | `q_model` | Độ ẩm riêng, kg/kg |
| Gió | `u10`, `v10` | Thành phần vector tại 10 m, m/s |
| Quang học | `aod550` | Độ dày quang học aerosol, không thứ nguyên |

Các phép chuyển đổi nằm trong [physics.py](../spark/jobs/lakehouse/physics.py).
API có thể dùng tên hiển thị như `pm25`; đọc catalog/metadata thay vì tự suy ra
tên biến, đơn vị hay phương pháp. Lấy metric chuẩn cuối cùng từ `dim_metric`.

Gió chỉ được suy ra khi u/v đồng thời, đúng đơn vị và earth-relative
(`uvRelativeToGrid=0`). Tính trọng số không gian trên u/v trước khi suy ra tốc
độ/hướng; gió lặng có hướng NULL. Tổng hợp kỳ dùng vector trung bình, không lấy
trung bình số học các góc. Thiếu metadata hướng thì giữ trạng thái unavailable.

## Định danh và thời gian

- `file_id` gắn với byte nguồn được xác minh bằng SHA-256 và URI Bronze.
- `series_id` phân biệt dataset, location, phương pháp và applicability.
  Không trộn các chuỗi có phương pháp hoặc mức đại diện không tương thích.
- `location_id` phân biệt tỉnh, trạm và điểm truy vấn. Với API Ninjas, điểm được
  xác định bởi nguồn, source key và tọa độ decimal chuẩn hóa chính xác. UUID mục
  tiêu collector chỉ là provenance vì cùng UUID có thể đã đổi tọa độ.
- `province_id` chỉ được gán khi khai báo nguồn khớp ánh xạ ranh giới. Điểm nằm
  ngoài tỉnh khai báo vẫn giữ tọa độ gốc và trạng thái chưa xác minh.
- `observed_at_utc`, `scheduled_at_utc`, `collected_at_utc` là ba đồng hồ khác
  nhau. API Ninjas không có observation clock thì `observed_at_utc` là NULL.
- Slot lưu theo UTC; ngày phân tích theo `Asia/Ho_Chi_Minh`. Khoảng xử lý dùng
  `[start_date, end_date)`: có ngày đầu, không gồm ngày cuối.

## AQI, dữ liệu thiếu và chất lượng

Overall AQI, IAQI từng chất, nồng độ vật lý và lượng phát thải là các đại lượng
riêng. CAMS dùng engine AQI sáu chất và trọng số tỉnh; đây là kết quả mô hình.
Không biến IAQI WAQI thành nồng độ hay tự tạo overall AQI từ CSV thiếu trường đó.

Đơn vị nồng độ native provider chưa được phê duyệt vẫn giữ ở
`native_value`/`native_unit`. Giá trị chuẩn hóa, tổng, min/max phải NULL và số
mẫu hợp lệ bằng 0 khi đơn vị chưa xác minh. Giá trị thiếu giữ NULL; số 0 thật
vẫn là 0; không forward-fill hay coi thiếu nguồn là AQI 0.
Nồng độ sáu chất của API Ninjas `/v1/airquality` có hợp đồng nguồn `µg/m³`;
đường nạp mới lưu trực tiếp giá trị này với đơn vị đã xác minh. Bản công bố cũ
cần nạp và công bố lại để nhận trạng thái mới. Thời tiết WAQI vẫn giữ trạng
thái đơn vị chưa xác minh.

Policy tập trung tại [policies.json](../spark/jobs/lakehouse/policies.json).
Quy tắc daily provider 18/24 giờ là candidate policy có cấu hình. AQI tháng/năm
lấy trực tiếp tổng và số ngày đủ điều kiện; không lấy trung bình 12 trung bình
tháng. Luôn giữ coverage, `quality_status`, `missing_reason`, `value_kind` và
phiên bản policy để giải thích kết quả.

Retry có nội dung giống hệt được gộp. Revision khác nhau cần quan hệ supersession
được xác minh; conflict/fork/cycle bị chặn hoặc quarantine theo contract.
Inventory thiếu, lỗi đọc và sai checksum không phải chứng cứ nguồn không có dữ
liệu. Policy có thể cho Ninjas vắng finalized runs mà giữ lịch sử cũ và ghi
availability; WAQI vẫn yêu cầu finalized runs hợp lệ.

## Phát thải và chỉ báo vượt ngưỡng

Climate TRACE giữ gas, cấp tổng hợp, nguồn, kỳ, đơn vị native, lượng âm
(removals), kỳ chưa đầy đủ và provenance. Mỗi truy vấn chọn một cấp
`totals`/`sectors`/`subsectors`/`source` để tránh cộng trùng giữa các cấp.
Đơn vị chưa xác minh và địa lý chưa phân bổ được giữ rõ ràng.
Đơn vị tham chiếu của Climate TRACE và các giá trị chưa xác minh trong bản
công bố hiện tại được ghi trong [Đơn vị nguồn và trạng thái xác minh](CHUA_XAC_MINH_DON_VI.md).

AQI category, chỉ báo WHO và kết quả tuân thủ quy chuẩn là các sản phẩm khác
nhau. Dữ liệu instantaneous không chứng minh trung bình khoảng đo theo quy
chuẩn; threshold/value/exceedance chưa đủ chứng cứ giữ NULL. Fact regulatory
hiện giữ trạng thái unavailable khi thiếu điều kiện; không diễn giải thành
đạt quy chuẩn. Các định nghĩa và tham chiếu nằm trong `lakehouse/contracts/`,
`lakehouse/references/` và mã engine tương ứng.

Màn hình phân tích dùng CAMS lịch sử trong bản Gold đã công bố. Để đối chiếu
tham khảo, mỗi mẫu theo giờ được giả định là trung bình một giờ ở điều kiện
khí chuẩn. Phép tính giữ nguyên giá trị số của nồng độ, không quy đổi đơn vị
hay thay đổi nguồn. Dữ liệu trước 12/09/2023 được đối chiếu hồi cứu theo giới
hạn ban đầu của QCVN 05:2023/BTNMT. Phạm vi có thể chọn phụ thuộc bản công bố.

API giữ chế độ `data_basis=verified` cho nồng độ quan trắc đã xác minh trung
bình một giờ. Bản ghi cần có `temporal_support=validated_1h_mean`, đơn vị
`ug/Nm3` hoặc `µg/Nm³` đã xác minh và lineage chứa
`reference_basis=qcvn_standard`, `measurement_type=measured`. Cả hai chế độ
yêu cầu đủ các giờ hợp lệ. Kỳ 8 giờ trượt từng giờ và được gán vào ngày Việt
Nam của giờ cuối cùng.

Xem [schema](LAKEHOUSE_SCHEMA.md), [luồng xử lý](PIPELINE.md) và
[hướng dẫn chạy](RUN_FROM_SCRATCH.md).
