# Lớp Silver

[Danh mục tài liệu](../README.md) · [Lệnh chạy](../operations/RUN.md#bronze--silver)

Silver chuẩn hóa batch Bronze đã hoàn tất thành bảng Iceberg có schema, đơn vị,
QC và lineage. Spark ghi `nessie.silver`; Trino đọc `iceberg.silver`. DDL nằm
trong [silver.sql](../../lakehouse/silver/silver.sql), keys và contracts trong
[Silver README](../../lakehouse/silver/README.md).

## Nhóm dữ liệu

| Nhóm | Bảng chính | Grain |
| --- | --- | --- |
| Metadata | `dataset`, `variable` | Dataset/version và biến nguồn |
| Theo dõi | `ingestion_run`, `data_quality_issue` | Physical attempt và finding |
| Hành chính | `admin_unit`, `admin_unit_source`, `admin_boundary` | Version đơn vị, mapping nguồn và geometry |
| Lưới CAMS | `cams_grid`, `cams_grid_point` | Grid và point/index |
| CAMS chuẩn hóa | `cams_cube_standard`, `cams_cube_standard_source` | Dataset × valid time × grid; metadata biến/batch |
| WAQI lịch sử | `waqi_daily_observation` | Dataset × station × ngày × biến |
| WAQI live | `waqi_hourly_observation`, `waqi_hourly_measurement` | Station × actual observation time; measurement thêm biến |
| API Ninjas | `province_air_quality_location`, `province_air_quality_hourly_observation`, `province_air_quality_hourly_measurement` | City proxy × snapshot hour; measurement thêm biến |
| Climate TRACE | `emission_aggregate`, `emission_source`, `emission_source_observation` | Native hierarchy/period/source/variable |

## CAMS

Job hiện tại `cams_bronze_to_silver.py`, pipeline `4.1.0`, mặc định source version
`EAC4-hourly-v1`. Cần 20 biến cùng grid/time và analysis step zero. Chấp nhận
hourly instantaneous; giữ lịch sử cadence 3 giờ với identity/contract riêng,
không resample hay đổi nhãn thành hourly mean.

| Biến | Đơn vị gốc | Đơn vị Silver |
| --- | --- | --- |
| `pm1`, `pm2p5`, `pm10` | kg/m³ | µg/m³, nhân 10⁹ |
| `co`, `no2`, `so2`, `o3` | kg/kg | µg/m³, nhân mật độ khí và 10⁹ |
| Bốn biến `*_column` | kg/m² | mg/m², nhân 10⁶ |
| `t2m`, `d2m`, `t_model` | K | °C |
| `sp`, `mslp` | Pa | hPa |
| `u10`, `v10` | m/s | m/s |
| `q_model` | kg/kg | kg/kg |
| `aod550` | Không thứ nguyên | 1 |

Mật độ khí tính ở model level 60 từ hybrid coefficients, `sp`, `t_model`,
`q_model` đồng bộ. Không dùng áp suất mực biển hoặc nhiệt độ 2 m thay thế.
Công thức và kiểm tra hệ tọa độ trong
[Silver jobs](../../spark/jobs/silver/README.md#cams-cube).
`cams_cube_standard_source` giữ file/hash, units, conversion và provenance.
Các bảng legacy `cams_cube` giữ giá trị gốc, không dùng lẫn với standardized cube.

## Semantics các nguồn khác

WAQI historical/live giữ provider AQI và IAQI, không gán µg/m³. WAQI live giữ
actual observation clock. API Ninjas là city proxy; scheduled/collection time
không phải actual observation time. Giá trị quan trắc không biết thời gian giữ
NULL, không lấy scheduled hour thay thế.

Climate TRACE giữ grain phát thải theo kỳ, sector và source; unit chưa xác minh
trong CSV giữ unknown/NULL. Hai nguồn hành chính cùng bổ sung đơn vị, lineage
và geometry; mã hành chính giữ dạng string có số 0 đầu. Quần đảo liên kết với
Đà Nẵng/Khánh Hòa, không tạo thêm hai tỉnh.

## Retry, QC và đầu vào Gold

Dataset ID xác định từ source/name/version; logical run gồm dataset, Bronze
batch và pipeline version. Mỗi physical attempt có run ID riêng. Batch/version
đã thành công được skip; trùng exact được đếm, conflict logical key làm run lỗi.
File-derived rows giữ hash/locator hoặc join qua source sidecar.

Run lỗi có thể để lại dữ liệu từng chunk. Chỉ nhận rows thuộc run `succeeded`
làm input Gold. Missing giữ NULL và reason; không ép bằng 0. Spark dùng timezone
`Asia/Ho_Chi_Minh`, còn `*_utc` giữ ý nghĩa UTC.
