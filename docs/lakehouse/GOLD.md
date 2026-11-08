# Lớp Gold

[Danh mục tài liệu](../README.md) · [Lệnh chạy](../operations/RUN.md#silver--gold)

Gold là lớp phân tích Iceberg đã materialize. Spark đọc Silver có run thành công,
pin source snapshots, tạo facts/marts rồi validate trước publication. Trino và
FastAPI chỉ phục vụ các snapshot trong release/timeline đã công bố.

## Nhóm bảng

| Nhóm | Bảng và vai trò |
| --- | --- |
| Dimensions | Địa giới, location, series, metric, thời gian, AQI method/breakpoint |
| Spatial bridge | Cache trọng số giao grid–boundary theo phiên bản geometry/method |
| Concentration | `fact_air_quality_hourly`, `fact_measurement_provenance` |
| VN_AQI tham chiếu | `fact_aqi_hourly`, `fact_aqi_daily` và pollutant components |
| AQI mô hình CAMS | `fact_air_quality_hourly_estimated`, `fact_model_aqi_hourly`, `fact_model_aqi_daily` |
| Concentration serving | `mart_air_quality_hourly`, `mart_air_quality_daily`, `mart_air_quality_monthly`, `mart_source_quality_daily` |
| Môi trường | `fact_environmental_hourly`, `mart_environmental_daily`, `mart_environmental_monthly` |
| Publication | `gold_release`, `gold_current_release`, `gold_timeline`, `gold_timeline_current` |
| Projection | `serve_air_quality_daily` và `gold_serving_manifest` |
| Native | WAQI station daily và Climate TRACE emission facts/mart |

[gold.sql](../../lakehouse/gold/gold.sql) là DDL thực thi;
[SCHEMA.md](../../lakehouse/gold/SCHEMA.md) mô tả fields/partitions. Projection
`serve_air_quality_daily` được tạo bởi `historical_projection.py`.

## Grain, nguồn và không gian

Concentration facts có grain series × giờ UTC × metric. Giờ là khóa phân tích,
không tự biến instantaneous thành hourly mean. Facts sparse chỉ giữ record
thật; serving spine giữ expected slots/metrics và biểu diễn phần thiếu.

CAMS hiện dùng source version `EAC4-hourly-v1`, contract
`cams-eac4-hourly-model-v2.json`, sáu nồng độ và 14 biến môi trường. Historical
CAMS 3 giờ có contract riêng. Gold không áp dụng lại unit conversion Silver.
Province values tổng hợp theo diện tích giao giữa grid và geometry, giữ coverage
và vertical/temporal support. Có 34 tỉnh/thành; Hoàng Sa thuộc Đà Nẵng, Trường Sa
thuộc Khánh Hòa. Giá trị vùng không phải phép đo trạm.

WAQI historical giữ AQI ngày native. Climate TRACE giữ phát thải theo kỳ, unit
chưa xác minh không tự thành tấn. Supabase live publish provider AQI riêng ở
channel `provider_air_quality`: WAQI station và API Ninjas city proxy là các
compatibility lanes riêng. Không trộn chúng vào CAMS concentration timeline.

Climate TRACE source Gold giữ tọa độ nullable theo đúng source observation.
Spatial Public chỉ dùng tọa độ ở kỳ phát thải tương ứng (từ 2026 trở đi), kiểm
tra point-in-polygon lúc truy vấn; bản ghi lịch sử thiếu tọa độ không kế thừa vị
trí từ dimension mới hơn.

## AQI

| Phương pháp | Đầu vào và cách hiểu |
| --- | --- |
| `vn-aqi-1459-2019-project-v1` | VN_AQI tham chiếu, cần verified monitoring hourly means và eligibility gates |
| `cams-model-aqi-trapezoidal-v2` | AQI ước tính từ CAMS instantaneous, interval means hình thang, sáu chất |
| Provider AQI | Chỉ số do nguồn cung cấp, giữ origin/provider/scheme |

Model v2 gồm PM2.5, PM10, CO, NO₂, SO₂, O₃; profile
`cams_model_six_pollutants_v2`. PM ở model surface, khí ở model level 60.
NowCast dùng 12 fixed hourly slots và daily gas statistics có window riêng.
Job đọc halo 11 giờ trước scope và endpoint cuối scope cho derivation, chỉ
publish facts trong scope `[start,end)`.

CAMS instantaneous không đủ điều kiện VN_AQI tham chiếu. AQI NULL giữ status và
reason ngay cả khi nồng độ có giá trị. PM1, weather, AOD, column masses và
emissions không tham gia AQI. Không lấy trung bình AQI thành chỉ số tháng.
Reference daily gate 24/24 hourly means là chính sách bảo thủ của dự án.

## Release, timeline và serving

Mỗi release có input/output snapshot mappings và scope ngày Việt Nam, end
exclusive. `gold_current_release` là pointer một release; lịch sử dựa vào
`gold_timeline_current` và immutable timeline manifests. Reader resolve timeline
một lần rồi đọc đúng snapshots, giữ provenance xuyên suốt request/pagination.

Correction thay cả scope, gồm key đã bị xóa. Withdrawal dùng tombstone, không
fallback chunk cũ; rollback chọn whole validated timeline. Method, units hoặc
geography không tương thích cần lane riêng. Không trộn snapshot heads với
release đã pin.

Daily projection tối ưu concentration/reference reads cho đúng timeline.
Monthly tổng hợp sum/count từ canonical daily data, không trung bình daily
means. Model AQI đọc facts riêng. Environmental endpoint cần `release_id` và
thời điểm trong release.

## Vận hành

- Pipeline đầy đủ: [RUN.md](../operations/RUN.md).
- Airflow ba DAG: [hướng dẫn Airflow](../airflow/daily-supabase-pipeline.md).
- Dựng lại CAMS từ Silver có sẵn: [CAMS rebuild](../../lakehouse/gold/AIRFLOW_REBUILD.md).
- Replay, rollback, withdrawal và retention: [Gold runbook](../../lakehouse/gold/RUNBOOK.md).
- Runtime FE/BE: [Dashboard](../dashboard/run-dashboard.md).

Mọi writer phải tuần tự. Lock của host runner và pool Airflow không thay thế
khóa giữa nhiều host. Retention hiện chỉ báo cáo, không tự expire snapshots hay
xóa file MinIO đang được release/timeline tham chiếu.
