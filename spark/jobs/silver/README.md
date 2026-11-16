# Bronze → Silver Spark jobs

Jobs đọc Bronze có manifest hoàn tất và ghi Iceberg `nessie.silver`.
Trino truy vấn cùng dữ liệu qua `iceberg.silver`. Chạy lệnh từ repository root
với [luồng xử lý](../../../docs/PIPELINE.md); keys/contracts
đầy đủ ở [schema lakehouse](../../../docs/LAKEHOUSE_SCHEMA.md).

| Job | Đầu vào | Đầu ra chính |
| --- | --- | --- |
| `admin_bronze_to_silver.py` | JSON/CSV/GeoJSON tham chiếu | `admin_unit`, `admin_unit_source`, `admin_boundary` |
| `cams_bronze_to_silver.py` | 20 biến GRIB đồng bộ của một năm; các năm được điều phối tuần tự | `cams_grid`, `cams_grid_point`, `cams_cube_standard`, `cams_cube_standard_source` |
| `waqi_bronze_to_silver.py` | CSV AQI lịch sử | Station/source/variable và daily observations |
| `climate_trace_bronze_to_silver.py` | Emission CSV | Aggregate/source/source observations |
| `supabase_bronze_to_silver.py` | Raw JSON/manifest cloud | WAQI live hoặc `province_air_quality_*` |

## CAMS cube

Pipeline `4.1.0` mặc định source version `EAC4-hourly-v1`. Mỗi record chứa
dataset, valid time, grid và 20 `ARRAY<FLOAT>` cùng thứ tự điểm lưới. Mảng tính
float64 trước khi lưu float32; GRIB gốc trong Bronze là nguồn chính xác ban đầu.
Array position ứng với `cams_grid_point.grid_point_id` từ 0; Trino array indexing
bắt đầu từ 1.

Job nhận `--bronze-path`, tùy chọn `--source-version`. DAG chọn tệp năm theo khoảng ngày và phần giờ đệm; mỗi batch Silver nhận đúng 20 tệp từ một năm. Khi chạy thủ công `landing_to_bronze.py`, truyền `--year YYYY` để tạo riêng một batch 20 biến cho năm đó. Job kiểm tra `paramId`,
`shortName`, units, vertical support, analysis step zero, giờ UTC, ordered grid,
finite values và đủ message alignment. Không nội suy giờ thiếu. Version/contract
lịch sử 3 giờ được giữ riêng. Native cube legacy không bị chuyển đổi tự động.

| Biến | Chuyển đổi |
| --- | --- |
| `pm1`, `pm2p5`, `pm10` | kg/m³ × 10⁹ → µg/m³ |
| `co`, `no2`, `so2`, `o3` | kg/kg × mật độ local × 10⁹ → µg/m³ |
| `*_column` | kg/m² × 10⁶ → mg/m² |
| `t2m`, `d2m`, `t_model` | K − 273.15 → °C |
| `sp`, `mslp` | Pa ÷ 100 → hPa |
| `u10`, `v10`, `q_model`, `aod550` | Giữ đơn vị m/s, kg/kg, 1 tương ứng |

Khí và `t_model`/`q_model` ở hybrid model level 60. Mật độ tính trước spatial
aggregation, dùng coefficients L60 và inputs đồng bộ:

```text
p_half[k] = A[k] + B[k] * sp_Pa
p_full[60] = (p_half[59] + p_half[60]) / 2
Tv_K = t_model_K * (1 + (1 - 0.621981) / 0.621981 * q_model)
rho_kg_m3 = p_full[60] / (287.05 * Tv_K)
gas_ug_m3 = native_kg_kg * rho_kg_m3 * 1e9
```

GRIB `pv` gồm 61 A [Pa] và 61 B [1]; coefficients có sẵn được validate với
reference L60 trong [cams_physics.py](cams_physics.py). Không thay bằng L137,
`mslp` hoặc nhiệt độ 2 m. Thiếu/invalid density inputs hoặc grid alignment làm
run fail, không dùng default mật độ hay clipping.

`cams_cube_standard_source` giữ path/hash, source/stored units, conversion và
coefficient provenance. Job dùng disk tạm để đọc GRIB và ghi MERGE theo chunks
512 time steps. Bố trí dung lượng tạm cho 20 tệp của năm đang xử lý; Gold vẫn dùng phạm vi ngày được chọn.
Chỉ đọc cube thuộc `ingestion_run.status='succeeded'`; run lỗi có thể đã commit
một số chunk. Không scale lại standard arrays ở Gold.

## Supabase live

`supabase_bronze_to_silver.py` cần `--source waqi|api_ninjas` và `--bronze-path`.
WAQI dùng observation time provider; IAQI là chỉ số, không phải concentration.
Snapshot corrections chọn row theo collection provenance, ghi finding thay vì
âm thầm tạo trạm mới.

API Ninjas giữ city proxy, scheduled snapshot và collected time; actual
observation clock không được suy từ lịch gọi. Concentration standard unit/value
chưa được source contract xác minh giữ NULL. Mapping hành chính đối chiếu tên
và boundary, giữ confidence/warning; không biến proxy thành province area mean.
Xem [hướng dẫn chạy](../../../docs/RUN_FROM_SCRATCH.md#6-nạp-dữ-liệu-api-hằng-ngày) để chạy daily qua Airflow.

## QC và retry

Mọi job dùng dataset/source/version identity, physical run và Bronze lineage.
Exact duplicates được loại/đếm; conflicting logical keys làm run fail. Missing
không đổi thành 0. Run cùng dataset/batch/pipeline version đã thành công được
skip. Chạy các writers tuần tự, dùng helper/lệnh trong RUN để truyền đúng
`--py-files common.py` và `cams_physics.py` cho CAMS.
