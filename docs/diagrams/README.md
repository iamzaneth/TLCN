# Sơ đồ dữ liệu TLCN

Thư mục này chứa các mô hình DBML tinh gọn để nhập vào
[dbdiagram.io](https://dbdiagram.io/) và xuất ERD phục vụ luận văn. Các sơ đồ
tập trung vào thực thể nghiệp vụ và phân tích, không trình bày toàn bộ schema
vận hành của lakehouse.

## Quy ước

- `PK`, `unique` và `Ref` biểu diễn ràng buộc logic do Spark ETL kiểm tra;
  Apache Iceberg không thực thi primary key hoặc foreign key vật lý.
- Tên bảng, cột và kiểu dữ liệu hiển thị giữ nguyên theo
  `lakehouse/silver/silver.sql`.
- Các bảng quản lý pipeline và truy vết như `dataset`, `ingestion_run`,
  `data_quality_issue`, source mapping và source provenance được loại khỏi ERD.
- Trong bảng nghiệp vụ, chỉ các cột cần để nhận biết grain, quan hệ, thời gian,
  vị trí và giá trị phân tích được giữ lại. Việc một cột không xuất hiện trên
  hình không có nghĩa cột đó bị xóa khỏi Iceberg.
- `dataset_id` vẫn được giữ ở một số fact/cube để thể hiện grain và phân biệt
  nguồn dữ liệu, nhưng bảng registry `dataset` không được vẽ.
- Chỉ khai báo `Ref` khi quan hệ có căn cứ từ DDL, hợp đồng schema hoặc code
  Spark. ID hành chính có thể được giữ như thuộc tính mà không vẽ quan hệ nếu
  dimension hành chính không nằm trong sơ đồ đó.

## Silver – mục 3.7.3

### `silver/cams.dbml` — 3 bảng

- `cams_grid`: định nghĩa lưới và phạm vi không gian;
- `cams_grid_point`: các điểm có thứ tự trong lưới;
- `cams_cube_standard`: cube chuẩn hóa theo dataset, thời gian và grid.

Sơ đồ chỉ hiển thị sáu mảng chất ô nhiễm chính cùng nhiệt độ và hai thành phần
gió. Các mảng CAMS còn lại vẫn tồn tại trong DDL nhưng được lược khỏi ERD. Vị trí
trong mọi mảng tương ứng với `cams_grid_point.grid_point_id`.

### `silver/climate_trace.dbml` — 5 bảng

- `variable`: ý nghĩa và đơn vị biến phát thải;
- `admin_unit`: đơn vị hành chính được ánh xạ;
- `emission_aggregate`: phát thải tổng hợp theo kỳ và hierarchy;
- `emission_source`: nguồn điểm/tài sản;
- `emission_source_observation`: lượng phát thải theo nguồn, năm và biến.

`emission_aggregate` và nhánh source-level có grain khác nhau nên không có quan
hệ trực tiếp. Các bảng pipeline, QC và provenance đã được loại bỏ.

### `silver/waqi_api_ninjas.dbml` — 8 bảng

- dimension biến: `variable`;
- WAQI: `waqi_station`, `waqi_daily_observation`,
  `waqi_hourly_observation`, `waqi_hourly_measurement`;
- API Ninjas: `province_air_quality_location`,
  `province_air_quality_hourly_observation`,
  `province_air_quality_hourly_measurement`.

Sơ đồ giữ cả nhánh WAQI lịch sử theo ngày và WAQI live theo giờ. API Ninjas được
thể hiện riêng ở grain city proxy × snapshot hour. Các bảng alias, availability,
boundary, ingestion và source metadata được lược bỏ để hình dễ đọc.

## Gold – mục 3.9.6

### `gold/overview.dbml` — Hình 3.9.6a

Fact Constellation tổng thể gồm bốn conformed dimensions tiêu biểu và bốn fact
đại diện cho nồng độ, AQI, môi trường và phát thải. Nhánh phát thải đứng độc lập
vì chưa có conformed dimension tương ứng trong Gold.

### `gold/air_quality_aqi.dbml` — Hình 3.9.6b

Mô hình nồng độ và AQI gồm các dimension series, metric, hour, AQI method cùng
fact nồng độ giờ, AQI thành phần giờ, AQI tổng giờ và AQI tổng ngày. Không nối
pollutant của AQI fact trực tiếp với `dim_metric` vì các fact đó không lưu
`metric_id`.

### `gold/cams_environmental.dbml` — Hình 3.9.6c

Mô hình CAMS gồm location, series, metric, environmental fact, estimated
concentration và hai model AQI fact. `fact_environmental_hourly.metric` là tên
metric vật lý, không phải khóa của `dim_metric`. Model `method_version` cũng
được giữ tại fact vì pipeline chưa materialize method CAMS tương ứng vào
`dim_aqi_method`.

### `gold/emissions.dbml` — Hình 3.9.6d

Hai fact Climate TRACE giữ nguyên grain native và không có `Ref`. Gold hiện chưa
có dimension cho emission source, pollutant, sector, country hoặc period; hai
fact cũng không có quan hệ cha–con và không được cộng qua các hierarchy chồng
lặp.

## Cách sử dụng

1. Mở dbdiagram.io và chọn **Import → DBML**.
2. Chọn một file trong `docs/diagrams/silver/` hoặc `docs/diagrams/gold/`.
3. Sắp xếp các bảng theo chiều đọc của luận văn và xuất SVG/PDF hoặc ảnh độ
   phân giải cao.
4. Ghi chú dưới hình rằng đây là logical ERD rút gọn; schema Iceberg đầy đủ nằm
   trong `lakehouse/silver/silver.sql` hoặc `lakehouse/gold/gold.sql`.

Nguồn đối chiếu:

- `lakehouse/silver/silver.sql`;
- `lakehouse/silver/README.md`;
- `spark/jobs/silver/README.md`;
- các Spark job tương ứng trong `spark/jobs/silver/`;
- `lakehouse/gold/gold.sql` và `lakehouse/gold/SCHEMA.md`;
- các Spark job tương ứng trong `spark/jobs/gold/`.
