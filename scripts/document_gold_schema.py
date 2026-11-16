"""Generate docs/LAKEHOUSE_SCHEMA.md from both executable Iceberg schemas.

The historical script name is retained for existing callers. No Spark or cloud
connection is needed; column types, nullability and partitions come from DDL.
"""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'spark/jobs/lakehouse'))
from core import GOLD, SILVER, PHYSICAL, KEYS

info={
'dim_location':('One geographic or source-backed immutable request-point identity','Silver location','All dashboards, maps, station/province detail','Geographic identity and independently validated province association','dim_series.location_id'),
'dim_admin_unit':('One province and boundary version','Silver geography','Maps and administrative filters','Versioned province identity','dim_boundary.admin_unit_id'),
'dim_boundary':('One administrative boundary component','Silver geography','Maps and geography API','Geometry, islands and boundary provenance','dim_admin_unit.admin_unit_id'),
'dim_source':('One source dataset identity','Silver series and emission','Source filters and provenance','Provider/model/inventory distinction','dim_series.source_id; fact_emission.dataset_source_id'),
'dim_series':('One dataset/location/method/applicability identity','Silver series','Every historical consumer','Compatible analytical lane with active interval','dim_source.source_id; dim_location.location_id; dim_aqi_method.method_id'),
'dim_metric':('One metric/unit/verification identity','Metric stage, native observation and emission','Metric selectors and units','Prevent index/concentration/unit identity collisions','Measurement/IAQI/emission/regulatory facts.metric_id'),
'dim_aqi_method':('One method/origin/applicability identity','Silver series','AQI selection, categories, provenance','Explicit scientific method identity','dim_series.method_id'),
'dim_date':('One Vietnam local calendar date','Complete calendar years spanning daily AQI','Heatmaps and period selection','Leap-year-aware calendar','fact_aqi_daily.local_date'),
'aqi_hourly':('One series and UTC hour slot','CAMS model; WAQI actual-hour selection; Ninjas scheduled slot','Dashboard and hourly station/province charts','Source-specific overall hourly AQI','dim_series.series_id'),
'aqi_daily':('One series and Vietnam local day','CAMS model; WAQI native overall; provider eligible slot mean','Daily charts, heatmaps, calendar','Daily AQI with explicit kind, coverage and eligibility','dim_series.series_id; dim_date.local_date'),
'aqi_period':('One series, monthly/yearly grain and local period start','Eligible daily AQI','Monthly/yearly charts and Expert analysis','Daily sum/count/mean, calendar coverage and extrema','dim_series.series_id'),
'metric_period':('One series, metric, grain and UTC period start','CAMS normalized fields and provider IAQI','Internal dimensional projection only','Internal stage; never a backend fallback','dim_series.series_id'),
'fact_pollutant_measurement':('One series, metric identity, grain and period start','CAMS concentrations/columns; native provider evidence','Pollutant charts and Expert analysis','Physical/native values distinct from IAQI','dim_series.series_id; dim_metric.metric_id'),
'fact_environmental_measurement':('One series, metric identity, grain and period start','CAMS atmosphere/wind; provider native weather','Weather charts and Expert analysis','Verified fields and explicit native uncertainty','dim_series.series_id; dim_metric.metric_id'),
'fact_pollutant_iaqi':('One series, metric identity, grain and period start','WAQI and Ninjas components','Provider pollutant history and station detail','Native pollutant IAQI in AQI units','dim_series.series_id; dim_metric.metric_id'),
'fact_emission':('One canonical source inventory record','Climate TRACE','Admin/Public emissions maps and charts','Signed reported quantities at one hierarchy level','dim_source.source_id via dataset_source_id; dim_metric.metric_id'),
'fact_data_quality':('One series and local day','Daily AQI quality state','Quality panels and diagnostics','Source-specific coverage and eligibility','dim_series.series_id'),
'fact_regulatory_exceedance':('One series, metric, local date and standard','Eligible concentration evidence or explicit unavailable state','Admin exceedance evidence','Threshold/window evidence; no fabricated compliance','dim_series.series_id; dim_metric.metric_id')}

LEGACY_KEYS = {
    'dataset': 'dataset_id; định danh tự nhiên: source_system, dataset_name, source_version',
    'ingestion_run': 'run_id; lần thử: logical_run_id, attempt_number',
    'data_quality_issue': 'issue_id',
    'variable': 'variable_id; định danh tự nhiên: source_system, source_variable, measurement_kind',
    'admin_unit': 'admin_unit_version_id',
    'admin_unit_source': 'admin_unit_version_id, dataset_id, source_admin_code, source_record_locator',
    'admin_boundary': 'boundary_id',
    'cams_grid': 'grid_id',
    'cams_grid_point': 'grid_id, grid_point_id',
    'cams_cube_source': 'dataset_id, bronze_batch_id, column_name',
    'cams_cube': 'dataset_id, valid_time, grid_id',
    'cams_cube_standard_source': 'dataset_id, bronze_batch_id, column_name',
    'cams_message_metadata': 'dataset_id, valid_time, grid_id, column_name',
    'cams_cube_standard': 'dataset_id, valid_time, grid_id',
    'waqi_station': 'station_id',
    'waqi_station_source': 'dataset_id, source_station_key',
    'waqi_station_variable': 'dataset_id, station_id, variable_id',
    'waqi_daily_observation': 'dataset_id, station_id, observation_date, variable_id',
    'waqi_hourly_observation': 'dataset_id, station_id, observation_time_utc',
    'waqi_hourly_measurement': 'dataset_id, station_id, observation_time_utc, variable_id',
    'emission_aggregate': 'aggregate_id',
    'emission_source': 'source_id',
    'emission_source_observation': 'dataset_id, source_id, year_label, variable_id',
    'province_air_quality_location': 'dataset_id, source_location_id',
    'province_air_quality_hourly_observation': 'dataset_id, proxy_location_id, snapshot_hour_utc',
    'province_air_quality_hourly_measurement': 'observation_id, variable_id',
    'provider_revision': 'ingestion_run_id, revision_id',
    'provider_scope': 'ingestion_run_id',
}
LEGACY_PURPOSE = {
    'dataset': 'Đăng ký dataset và phiên bản nguồn.',
    'ingestion_run': 'Trạng thái, fingerprint và số lượng bản ghi của từng lần ingest/retry.',
    'data_quality_issue': 'Lỗi chất lượng đến mức dòng hoặc trường, kèm chứng cứ gốc.',
    'variable': 'Danh mục biến; phân biệt AQI, nồng độ, thời tiết và phát thải.',
    'admin_unit': 'Đơn vị hành chính có phiên bản và hiệu lực.',
    'admin_unit_source': 'Ánh xạ đơn vị hành chính về bản ghi nguồn.',
    'admin_boundary': 'Ranh giới hành chính WKB và provenance.',
    'cams_grid': 'Định nghĩa lưới GRIB.',
    'cams_grid_point': 'Chỉ số điểm, hàng/cột và tọa độ trên lưới.',
    'cams_cube_source': 'File nguồn, đơn vị và thông tin chuyển đổi cho từng biến CAMS.',
    'cams_cube': 'Cube CAMS dạng rộng: một thời điểm/lưới, 20 mảng giá trị gốc.',
    'cams_cube_standard_source': 'Lineage và quy tắc chuyển đổi cube chuẩn hóa.',
    'cams_message_metadata': 'Metadata từng message GRIB, gồm hướng vector gió.',
    'cams_cube_standard': 'Cube rộng sau chuyển đổi đơn vị.',
    'waqi_station': 'Danh mục trạm WAQI.',
    'waqi_station_source': 'Ánh xạ tên/ID trạm nguồn về trạm chuẩn.',
    'waqi_station_variable': 'Biến có sẵn theo trạm/dataset.',
    'waqi_daily_observation': 'AQI thành phần theo trạm, ngày và biến từ CSV lịch sử.',
    'waqi_hourly_observation': 'Quan trắc WAQI theo thời điểm thực, gồm overall AQI nếu có.',
    'waqi_hourly_measurement': 'Các thành phần ô nhiễm/thời tiết của quan trắc WAQI.',
    'emission_aggregate': 'Phát thải Climate TRACE theo cấp tổng/ngành/phân ngành.',
    'emission_source': 'Danh mục nguồn/cơ sở phát thải và vị trí.',
    'emission_source_observation': 'Lượng phát thải theo nguồn, năm và biến.',
    'province_air_quality_location': 'Thông tin mục tiêu lấy mẫu API Ninjas.',
    'province_air_quality_hourly_observation': 'Tóm tắt AQI API Ninjas theo khung giờ thu thập.',
    'province_air_quality_hourly_measurement': 'Thành phần API Ninjas, giữ giá trị native/standard riêng.',
    'provider_revision': 'Toàn bộ revision chuẩn hóa; Gold dùng để giải quyết supersession/conflict.',
    'provider_scope': 'Inventory và chứng cứ đầy đủ cho một scope ingest provider.',
}
SILVER_PURPOSE = {
    'input_file': 'Định danh byte nguồn bằng SHA-256, kích thước và URI Bronze.',
    'geography': 'Thành phần ranh giới tỉnh/đảo và file nguồn.',
    'location': 'Định danh tỉnh, trạm hoặc điểm yêu cầu provider.',
    'series': 'Chuỗi theo dataset, vị trí, phương pháp và applicability.',
    'cams_grid': 'Tọa độ lưới CAMS có thứ tự.',
    'cams_cube': 'Cube dạng dài: một lưới, thời điểm UTC và metric; values là mảng FLOAT.',
    'observation': 'Quan trắc chuẩn hóa có revision, quality, native value và ba đồng hồ thời gian.',
    'emission': 'Bản ghi phát thải giữ gas, cấp tổng hợp, kỳ, đơn vị và lineage.',
    'spatial_weight': 'Trọng số điểm lưới theo geography và phiên bản thuật toán.',
    'change_event': 'Chứng cứ thay đổi/revision và chuyển slot; không suy diễn hỗ trợ mọi loại correction.',
}


def tables(relative):
    sql = (ROOT / relative).read_text()
    pattern = r'CREATE TABLE IF NOT EXISTS (nessie\.(\w+)\.(\w+))\s*\((.*?)\)\s*USING iceberg(.*?);'
    result = list(re.finditer(pattern, sql, re.S))
    if len(result) != len(re.findall(r'CREATE TABLE IF NOT EXISTS', sql)):
        raise ValueError('Unparsed DDL in ' + relative)
    return result


def render(match):
    qualified, namespace, name, fields, tail = match.groups()
    logical = next((n for n in SILVER + GOLD if PHYSICAL.get(n, n) == name), name)
    if namespace == 'silver':
        purpose, key = LEGACY_PURPOSE[name], LEGACY_KEYS[name]
    elif namespace == 'aq_silver':
        purpose, key = SILVER_PURPOSE[name], ', '.join(KEYS[name])
    elif name in ('publication', 'current'):
        purpose = ('Registry publication, gồm pins, inputs, policy và kết quả validation.'
                   if name == 'publication' else 'Con trỏ channel history tới publication đã kích hoạt.')
        key = 'publication_id' if name == 'publication' else 'channel'
    else:
        purpose, key = info[logical][3] + '.', ', '.join(KEYS[logical])
    lines = [f'### {qualified}', '', purpose, '', f'- Khóa logic: `{key}`.']
    # DDL currently uses one partition transform; keep its parentheses verbatim.
    partition = re.search(r'PARTITIONED BY\s*\((.*?)\)\s*(?:LOCATION|TBLPROPERTIES)', tail, re.S)
    location = re.search(r"LOCATION\s+'([^']+)'", tail)
    lines.append('- Partition: ' + ('`' + partition[1].strip() + '`.' if partition else 'không phân vùng.'))
    lines.append('- Location: ' + ('`' + location[1] + '`.' if location else 'do catalog/warehouse quyết định.'))
    if namespace == 'aq_gold' and logical in info:
        grain, source, consumer, _, relations = info[logical]
        lines += [f'- Grain: {grain}.', f'- Quan hệ: {relations}.', f'- Đầu vào: {source}.', f'- Sử dụng: {consumer}.']
    lines += ['', '| Cột | Kiểu Spark / Iceberg | Cho phép NULL |', '| --- | --- | --- |']
    for field in fields.strip().split(','):
        column, kind = ' '.join(field.split()).split(' ', 1)
        required = kind.endswith(' NOT NULL')
        lines.append(f"| {column} | {kind.removesuffix(' NOT NULL')} | {'không' if required else 'có'} |")
    return '\n'.join(lines) + '\n'


def main():
    legacy = tables('spark/jobs/silver/legacy_silver.sql')
    canonical = tables('spark/jobs/lakehouse/schema.sql')
    intro = '''# Schema lakehouse

Schema được tạo từ [DDL Silver nguồn](../spark/jobs/silver/legacy_silver.sql),
[DDL chuẩn hóa và Gold](../spark/jobs/lakehouse/schema.sql) và khóa trong
[core.py](../spark/jobs/lakehouse/core.py). Tạo lại bằng:

```bash
python3 scripts/document_gold_schema.py
```

## Tầng lưu trữ và catalog

| Tầng | Spark | Trino | Nội dung |
| --- | --- | --- | --- |
| Landing | File host `data/landing/` | Không áp dụng | GRIB, CSV, JSON nguồn |
| Bronze | `s3a://lakehouse/bronze/` | Không có bảng Iceberg riêng | Byte nguồn bất biến, sidecar và manifest |
| Silver nguồn | `nessie.silver` | `iceberg.silver` | 28 bảng nguồn, run và provenance |
| Silver chuẩn hóa | `nessie.aq_silver` | `iceberg.aq_silver` | 10 bảng đầu vào chung cho Gold |
| Gold | `nessie.aq_gold` | `iceberg.aq_gold` | 8 dimension, 9 fact, 1 stage nội bộ và 2 bảng publication |

Có 58 khai báo bảng Iceberg trong hai DDL. Bootstrap tạo/kiểm tra 30 bảng
`aq_silver`/`aq_gold`; các job nguồn khởi tạo schema `silver` khi ingest.
Publication ghim 28 snapshot dữ liệu (10 Silver chuẩn hóa + 18 Gold),
không tính `publication`/`current`; các snapshot Silver nguồn dùng bởi build
được ghi riêng trong input/build contract. `nessie.gold` cũ không phải namespace
phục vụ lịch sử hiện tại.

Khóa trong tài liệu là khóa logic do ETL/MERGE/validation kiểm soát; Iceberg
không áp đặt PRIMARY KEY/FOREIGN KEY. Trạng thái bảng đang có được kiểm tra
bởi bootstrap và audit schema của job; DDL không tự migrate mọi bảng cũ.
UTC dùng cho slot/instant chuẩn hóa; `local_date` là ngày Asia/Ho_Chi_Minh.
Silver nguồn dùng session timezone Asia/Ho_Chi_Minh.

## Bronze: cấu trúc archive

Job lưu bản gốc và tạo mirror tương thích Silver nguồn tại
`s3a://lakehouse/bronze/legacy/<source>/<dataset>/batch_id=<id>/`:

- `files/`: file nguồn được xác minh SHA-256 và kích thước.
- `_file_metadata/`: Parquet gồm source_file, relative_file, source, dataset,
  file_format, file_size, file_sha256, modification_time, ingestion_timestamp,
  ingestion_date, batch_id, bronze_object. `modification_time` có thể NULL.
- `_ingestion_manifest/`: JSON gồm schema_version, source, dataset, batch_id,
  ingestion_date, ingestion_timestamp, file_count, total_bytes,
  input_fingerprint, landing_root, bronze_path. `landing_root` có thể NULL.

Retry không ghi đè mirror dở; có thể tạo prefix `attempt=<id>` mới.
Định nghĩa sidecar nằm trong [legacy_ingest.py](../spark/jobs/lakehouse/legacy_ingest.py).

## Quan hệ phân tích

```mermaid
erDiagram
    dim_source ||--o{ dim_series : source_id
    dim_location ||--o{ dim_series : location_id
    dim_aqi_method ||--o{ dim_series : method_id
    dim_admin_unit ||--o{ dim_boundary : admin_unit_id
    dim_series ||--o{ fact_aqi_hourly : series_id
    dim_series ||--o{ fact_aqi_daily : series_id
    dim_series ||--o{ fact_aqi_period : series_id
    dim_date ||--o{ fact_aqi_daily : local_date
    dim_series ||--o{ fact_pollutant_measurement : series_id
    dim_metric ||--o{ fact_pollutant_measurement : metric_id
    dim_series ||--o{ fact_environmental_measurement : series_id
    dim_metric ||--o{ fact_environmental_measurement : metric_id
    dim_series ||--o{ fact_pollutant_iaqi : series_id
    dim_metric ||--o{ fact_pollutant_iaqi : metric_id
    dim_source ||--o{ fact_emission : dataset_source_id
    dim_metric ||--o{ fact_emission : metric_id
    dim_series ||--o{ fact_data_quality : series_id
    dim_series ||--o{ fact_regulatory_exceedance : series_id
    dim_metric ||--o{ fact_regulatory_exceedance : metric_id
```

AQI tổng, IAQI thành phần, nồng độ và phát thải có bảng/metric riêng.
`stg_metric_period` là stage cho projection; backend đọc mô hình dim/fact
qua publication. [Mô tả dữ liệu](DATA.md) giải thích các định danh và đơn vị;
[luồng xử lý](PIPELINE.md) mô tả publication và đọc snapshot.

'''
    sections = [('Silver nguồn — nessie.silver', legacy),
                ('Silver chuẩn hóa — nessie.aq_silver', [m for m in canonical if m[2] == 'aq_silver']),
                ('Gold — nessie.aq_gold', [m for m in canonical if m[2] == 'aq_gold'])]
    output = intro
    for title, entries in sections:
        output += '## ' + title + '\n\n'
        output += '| Bảng | Số cột |\n| --- | --- |\n'
        for entry in entries:
            output += f'| `{entry[1]}` | {len(entry[4].strip().split(","))} |\n'
        output += '\n' + '\n'.join(render(entry) for entry in entries) + '\n'
    (ROOT / 'docs/LAKEHOUSE_SCHEMA.md').write_text(output)


if __name__ == '__main__':
    main()
