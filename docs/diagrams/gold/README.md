# Gold diagrams

Bốn file DBML trong thư mục tương ứng trực tiếp với các hình của mục 3.9.6:

- `overview.dbml`: Hình 3.9.6a, Fact Constellation tổng thể;
- `air_quality_aqi.dbml`: Hình 3.9.6b, nồng độ và AQI;
- `cams_environmental.dbml`: Hình 3.9.6c, môi trường và model AQI CAMS;
- `emissions.dbml`: Hình 3.9.6d, hai fact Climate TRACE native.

Các sơ đồ chỉ giữ fact, dimension và cột quan trọng. Bridge, reference,
publication, provenance, metadata, data mart và bảng vận hành không xuất hiện.
Mọi `Ref` là quan hệ logic có căn cứ từ DDL/tài liệu/ETL; Iceberg không thực thi
primary key hoặc foreign key vật lý.
