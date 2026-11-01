# Nguồn dữ liệu, grain và đơn vị

[Danh mục tài liệu](../README.md) · [Silver contracts](../../lakehouse/silver/README.md)

Tài liệu mô tả nguồn mà code hiện tại hỗ trợ. Số file, kỳ thời gian và dữ liệu
có sẵn phụ thuộc bản Landing/cloud được cung cấp; không dùng số đếm của một lần
kiểm kê cũ làm inventory hiện tại.

## Danh mục

| Nguồn/dataset | Đầu vào | Grain và ý nghĩa |
| --- | --- | --- |
| `CAMS/EAC4` | GRIB, 20 biến | Trường lưới instantaneous; current source version `EAC4-hourly-v1` |
| `waqi/historical` | CSV | AQI ngày theo station/source file và biến |
| `climate_trace/climate_trace_vietnam` | CSV | Phát thải theo kỳ, sector/subsector và nguồn |
| `reference/vietnam_administrative_divisions` | JSON/CSV/metadata | Mã, tên, hierarchy và tọa độ đại diện |
| `reference/vietnamese-provinces-database` | JSON/GeoJSON/metadata | Đơn vị hành chính và geometry ranh giới |
| Supabase `waqi/live` | Collection runs, manifest, JSON | Station và actual observation time, provider AQI/IAQI |
| Supabase `api_ninjas/province_air_quality` | Collection runs, manifest, JSON | City proxy tại snapshot hour, concentration/provider AQI theo payload |

Landing nằm dưới `data/landing/<source>/<dataset>/`. Dữ liệu live đi qua
[Supabase ingestion](../supabase/README.md). Dataset có thư mục nhưng thiếu input
không được coi là đã được chuẩn hóa hoặc công bố.

## CAMS EAC4

| Biến Silver | `paramId` | Đơn vị gốc → chuẩn |
| --- | --- | --- |
| `pm1`, `pm2p5`, `pm10` | 210072, 210073, 210074 | kg/m³ → µg/m³ |
| `co`, `no2`, `so2`, `o3` | 210123, 210121, 210122, 210203 | kg/kg → µg/m³ bằng mật độ khí |
| `co_column`, `no2_column`, `so2_column`, `o3_column` | 210127, 210125, 210126, 210206 | kg/m² → mg/m² |
| `t2m`, `d2m` | 167, 168 | K → °C |
| `t_model`, `q_model` | 130, 133 | K → °C; kg/kg giữ nguyên |
| `sp`, `mslp` | 134, 151 | Pa → hPa |
| `u10`, `v10` | 165, 166 | m/s giữ nguyên |
| `aod550` | 210207 | Không thứ nguyên |

Định danh biến từ `paramId`, `shortName`, `units`, `typeOfLevel`, `level`, không
chỉ từ tên file. GRIB giữ `dataDate/dataTime`, `validityDate/validityTime`,
`step`, `stepType`, `dataType`, grid hash/shape và hybrid coefficients. Các mảng
giá trị dùng chung thứ tự grid point và phải đồng bộ thời gian/không gian.

CO/NO₂/SO₂/O₃ và `t_model`/`q_model` ở model level 60. Mật độ khí tính từ hybrid
pressure, surface pressure, model temperature và humidity; không lấy `mslp`
thay `sp`. Tổng cột không phải nồng độ gần mặt đất, AOD không phải PM2.5.
CAMS hourly instantaneous cũng không phải số đo trạm theo giờ. Source version
và contract lịch sử 3 giờ được giữ riêng.

Code chuyển đổi: [cams_physics.py](../../spark/jobs/silver/cams_physics.py).
Gold đọc standardized arrays, giữ metadata đơn vị và không scale lần hai.

## WAQI và API Ninjas

WAQI historical CSV có ngày và các cột biến nguồn; source filename giúp giữ
station identity khi file không khai báo đủ tọa độ/mã trạm. Các cột AQI/IAQI là
provider indices, không đổi nhãn thành nồng độ. Ô thiếu giữ NULL, số không hợp lệ
bị QC theo adapter.

WAQI live tách actual observation, scheduled hour và collected time. API Ninjas
location là city proxy; không có actual observation clock thì để NULL, dù đã
biết giờ gọi API. Không tổng hợp AQI station/city proxy thành AQI tỉnh hoặc dùng
provider index làm đầu vào concentration engine.

## Climate TRACE

Giữ native period (`year`/`month`), aggregation hierarchy (`totals`, `sectors`,
`subsectors`), pollutant/gas, source ID, source type và source coordinates khi có.
CSV không khai báo đơn vị thì Silver/Gold giữ unknown/NULL; không tự gán tấn hoặc
CO₂ tương đương. Phát thải theo kỳ không phải nồng độ không khí. Điểm của nguồn
tổng hợp vùng không mặc nhiên là vị trí nhà máy.

## Dữ liệu hành chính

Mã hành chính là string, giữ số 0 đầu. Hai nguồn tham chiếu có provenance và
snapshot riêng; snapshot date không phải ngày hiệu lực pháp lý cho mọi năm.
Tọa độ đại diện không thay thế polygon để spatial join.

Geography dashboard dùng 34 tỉnh/thành, Hoàng Sa trực thuộc Đà Nẵng (`48`),
Trường Sa trực thuộc Khánh Hòa (`56`). Các hình học quần đảo có thể được hiển thị
riêng nhưng không trở thành hai tỉnh bổ sung. Gold pin geometry hashes và
policy để kết quả tổng hợp có thể tái lập.

## Kiểm kê lại

Từ repository root, dùng virtualenv đã cài `backend/requirements-etl.txt`
theo [hướng dẫn scripts](../../scripts/README.md#cài-môi-trường-kiểm-thử):

```bash
backend/.venv/bin/python scripts/inventory_landing.py --help
backend/.venv/bin/python scripts/inventory_landing.py
```

Script ghi inventory/hash trong `reports/medallion_migration/`; có thể cần thư
viện ETL để giải mã GRIB. Xem [scripts README](../../scripts/README.md) cho lệnh
kiểm tra sâu hơn. Schema đích nằm trong
[silver.sql](../../lakehouse/silver/silver.sql) và
[gold.sql](../../lakehouse/gold/gold.sql).
