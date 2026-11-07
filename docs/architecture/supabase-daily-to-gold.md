# Kiến trúc Supabase → Bronze → Silver → Gold

Ngày lập: 03/11/2026  
Phạm vi: DAG `supabase_daily_to_gold`, hợp đồng dữ liệu Supabase và các job xử lý liên quan trong repository TLCN.

## 1. Tổng quan

Luồng dữ liệu của dự án thu thập WAQI và API Ninjas theo giờ trên Supabase, sau đó đồng bộ về lakehouse local và xử lý qua Bronze, Silver, Gold theo ngày.

**Downstream hiện là daily batch, chưa phải xử lý streaming liên tục.** Dữ liệu nguồn có tính cập nhật theo thời gian, nhưng DAG chỉ chạy lúc 00:30 giờ Việt Nam để xử lý ngày trước đó. Đây là khác biệt cần giữ rõ khi trình bày kiến trúc streaming của dự án.

Báo cáo được đối chiếu từ mã nguồn và tài liệu trong repository. Không thực hiện truy vấn Supabase production hoặc kiểm tra dịch vụ đang chạy. Repository không chứa đầy đủ SQL, Edge Functions và Cron triển khai collector trên cloud; vì vậy phần Supabase dưới đây mô tả **hợp đồng đầu vào mà pipeline local sử dụng**, không phải bản kiểm kê toàn bộ schema thực tế trên cloud.

## 2. Kiến trúc tổng thể

```mermaid
flowchart TD
    A[WAQI API] --> C[Collector trên cloud]
    B[API Ninjas] --> C
    C --> D[Supabase PostgreSQL<br/>collection_runs]
    C --> E[Supabase Storage<br/>raw-api: manifest và raw JSON]
    D --> F[Airflow: audit collection runs]
    F --> G[rclone: copy 24 prefix giờ UTC]
    E --> G
    G --> H[Staging local<br/>data/supabase-sync]
    H --> I[Spark Bronze<br/>kiểm tra manifest và SHA-256]
    I --> J[MinIO Bronze<br/>raw bất biến và metadata]
    J --> K[Spark Silver<br/>chuẩn hóa và kiểm tra chất lượng]
    K --> L[Iceberg Silver]
    L --> M[Spark Gold<br/>dimensions, facts, marts]
    M --> N[Iceberg Gold<br/>provider_air_quality]
    N --> O[Trino → Backend → Dashboard]
    P[Nessie Catalog] -. quản lý metadata và phiên bản .-> L
    P -. quản lý metadata và phiên bản .-> N
```

| Thành phần | Vai trò |
| --- | --- |
| Supabase PostgreSQL | Lưu trạng thái và metadata của các lượt thu thập |
| Supabase Storage | Lưu raw response và manifest trên cloud |
| Airflow | Xác định cửa sổ ngày, kiểm tra đầu vào, điều phối xử lý |
| rclone | Sao chép object từ Supabase về staging local |
| Spark | Kiểm tra, nạp, chuẩn hóa và xây dựng dữ liệu phân tích |
| MinIO | Lưu bytes vật lý: raw, Parquet và metadata Iceberg |
| Apache Iceberg | Cung cấp bảng, schema, partition, snapshot và thao tác cập nhật |
| Nessie | Quản lý catalog và phiên bản metadata của bảng |
| Trino | Truy vấn dữ liệu lakehouse để phục vụ ứng dụng |
| PostgreSQL local | Lưu metadata Airflow; tách biệt với PostgreSQL Supabase |

Spark ghi bảng qua catalog `nessie`; Trino đọc qua catalog `iceberg` kết nối đến cùng Nessie. Silver và Gold là bảng Iceberg lưu trên MinIO. Bronze hiện là object cùng sidecar metadata, không phải bảng Iceberg.

## 3. Cấu trúc Supabase

### 3.1. Bảng điều phối `public.collection_runs`

Mỗi bản ghi mô tả một lần thử thu thập của một nguồn tại một giờ lập lịch.

| Trường được pipeline sử dụng | Ý nghĩa |
| --- | --- |
| `run_id` | Định danh lượt thu thập |
| `source` | `waqi` hoặc `api_ninjas` |
| `scheduled_hour_utc` | Giờ UTC mà lượt thu thập đại diện |
| `attempt_number` | Số lần thử tại giờ lập lịch |
| `status` | Trạng thái lượt thu thập |
| `expected_records` | Số target dự kiến |
| `successful_records` | Số target có kết quả hợp lệ hoặc một phần |
| `failed_records` | Số target thất bại |
| `manifest_object_path` | Object key của manifest |
| `manifest_sha256` | SHA-256 dùng xác minh manifest |

Các trường này được xác nhận qua câu truy vấn và logic kiểm tra trong code. Báo cáo không suy đoán kiểu SQL, khóa chính, index, constraint hoặc các bảng cloud khác chưa có DDL trong repository.

Pipeline chỉ đọc run có trạng thái `succeeded` hoặc `partial`. Việc xuất hiện một file JSON trên Storage chưa đủ để file đó trở thành đầu vào hợp lệ: database là điểm chọn run, manifest xác nhận tập object thuộc run đó.

### 3.2. Bucket Storage `raw-api`

```text
raw-api/
├── waqi/
│   └── YYYY/MM/DD/HH/<collection_run_id>/
│       ├── manifest.json
│       └── <requested_source_uid>.raw.json
└── api_ninjas/
    └── YYYY/MM/DD/HH/<collection_run_id>/
        ├── manifest.json
        └── <location_key>.raw.json
```

Các prefix thời gian dùng UTC. Mỗi run có thư mục riêng, giúp giữ các lần thử khác nhau trong cùng một giờ.

### 3.3. Hợp đồng manifest

Manifest liên kết bản ghi database với raw response, bao gồm:

- `schema_version`, nguồn, collection run, giờ lập lịch, attempt và trạng thái.
- Số target dự kiến, thành công, thất bại.
- Danh sách target với `outcome`, `validation_status` và thông tin lỗi kiểm tra.
- Raw object path, `payload_sha256`, thời điểm `collected_at_utc`.
- Định danh station đối với WAQI hoặc metadata location đối với API Ninjas.

Chuỗi kiểm chứng:

```text
collection_runs
  → SHA-256 và nội dung manifest
    → danh sách target
      → đường dẫn và SHA-256 từng raw object
```

Metadata quan hệ phục vụ chọn run và kiểm soát trạng thái; nội dung response được lưu dưới dạng object để giữ nguyên dữ liệu nguồn và hỗ trợ truy vết.

## 4. Lịch chạy và cửa sổ dữ liệu

| Cấu hình | Giá trị trong code |
| --- | --- |
| DAG ID | `supabase_daily_to_gold` |
| Cron | `30 0 * * *` |
| Múi giờ | `Asia/Ho_Chi_Minh` |
| Ngày bắt đầu mặc định | `2026-11-05`, cấu hình bằng `AIRFLOW_SUPABASE_START_DATE` |
| `catchup` | `True` |
| `max_active_runs` | `1` |

Hàm `daily_window()` lấy `data_interval_end`, chuyển sang giờ Việt Nam, cắt về 00:00 và lấy ngày lịch trước đó. Scope dùng quy ước **đầu bao gồm, cuối loại trừ**: `[start, end)`.

Ví dụ interval kết thúc lúc 03/11/2026 00:30 giờ Việt Nam:

```text
business_date: 2026-11-02
end_date:      2026-11-03

Cửa sổ Việt Nam:
[2026-11-02 00:00 +07:00, 2026-11-03 00:00 +07:00)

Cửa sổ UTC:
[2026-11-01 17:00Z, 2026-11-02 17:00Z)

24 prefix được copy:
2026/11/01/17 ... 2026/11/01/23
2026/11/02/00 ... 2026/11/02/16
```

Không thể copy nguyên một folder ngày UTC để thay cho ngày Việt Nam.

Batch ID được tạo ổn định theo source và cửa sổ UTC. Retry cùng cửa sổ giữ cùng batch identity và đường dẫn Bronze. Trong DAG này, `ingestion_date` là ngày kết thúc cửa sổ theo lịch Việt Nam, không nhất thiết là ngày UTC thực tế của lần chạy hoặc retry.

`catchup=True` cho phép Airflow tạo các interval lịch còn thiếu. Cửa sổ được suy ra từ interval, không được đổi bằng cách nhập tùy ý ngày vào JSON trigger.

## 5. Đồ thị và cơ chế thực thi DAG

```mermaid
flowchart TD
    A[resolve_daily_window] --> B[check_lakehouse_services]
    B --> C[check_supabase_s3_config]
    C --> D[audit_supabase_collection_runs]
    D --> E[WAQI rclone]
    D --> F[Ninjas rclone]
    E --> G[WAQI Bronze]
    F --> H[Ninjas Bronze]
    G --> I[WAQI Silver]
    I --> J[Ninjas Silver]
    H --> J
    J --> K[WAQI Gold]
    K --> L[Ninjas Gold]
    L --> M[supabase_pipeline_complete]
```

Hai nhánh rclone/Bronze có thể chạy song song. Các bước Silver/Gold được xếp tuần tự. WAQI Gold chờ Ninjas Silver hoàn tất: đây là phụ thuộc điều phối, không phải WAQI cần dữ liệu Ninjas để tính AQI.

Airflow dùng LocalExecutor. Các task Spark chạy trong container riêng qua DockerOperator và Docker proxy. Lệnh submit sử dụng `--master local[1]`; các task này không submit lên Spark master/worker dạng cluster.

| Pool | Số slot trong cấu hình khởi tạo | Phạm vi |
| --- | ---: | --- |
| `bronze_sync` | 2 | rclone và Bronze |
| `iceberg_writer` | 1 | Silver/Gold, dùng chung giữa các DAG lakehouse |

Pool một writer giúp tuần tự hóa việc ghi Iceberg trong các DAG tuân thủ cấu hình này. Host runner chạy ngoài Airflow không được pool tự động kiểm soát.

## 6. Kiểm tra đầu vào

### 6.1. Kiểm tra dịch vụ và cấu hình

Health check bao gồm Docker proxy, MinIO, Nessie và Trino. Kiểm tra S3 Supabase yêu cầu endpoint HTTPS kết thúc bằng `/storage/v1/s3`, region, access key và secret key.

Các nhóm credential có vai trò khác nhau:

| Nhóm cấu hình | Công dụng |
| --- | --- |
| `AWS_CONNECTION_STRING` | JDBC PostgreSQL Supabase để đọc collection runs |
| `SUPABASE_S3_*` | rclone truy cập Supabase Storage qua S3 |
| `AWS_SECRET_KEY` | Service-role key dùng cho Storage REST fallback của Bronze |
| `MINIO_ROOT_*` | Truy cập object storage local |

Đường chạy qua staging không cần tải raw bằng Storage REST. Code Bronze vẫn cần JDBC username theo dạng `postgres.<project-ref>` để suy ra project.

### 6.2. Audit coverage

Audit kiểm tra 24 giờ dự kiến cho từng nguồn, chỉ nhận `succeeded` và `partial`. Trong mỗi giờ, attempt eligible có `attempt_number` lớn nhất được dùng để đánh giá coverage. Task kiểm tra manifest path có giá trị và SHA-256 đúng định dạng, nhưng chưa đọc toàn bộ bytes để xác minh hash.

```text
AIRFLOW_SUPABASE_MAX_MISSING_HOURS=23  # mặc định trong code
```

Mặc định cho phép mỗi source thiếu tới 23 giờ: chỉ cần ít nhất một giờ eligible để vượt điều kiện coverage. Đặt `0` nếu yêu cầu đủ 24 giờ eligible. Run `partial` vẫn được tính là eligible, không bảo đảm đủ toàn bộ target.

Audit báo giờ thiếu, số giờ partial và tỷ lệ coverage. Không sinh record thay thế giờ thiếu. Task được retry 6 lần, cách nhau 15 phút để chờ nguồn cloud hoàn tất.

## 7. Rclone và lớp Bronze

### 7.1. Staging

Rclone copy object thuộc 24 prefix vào:

```text
data/supabase-sync/<source>/<batch_id>/
```

Script dùng `rclone copy`, checksum và retry; staging là vùng trung chuyển, chưa phải dữ liệu Bronze đã commit.

### 7.2. Kiểm chứng và nạp Bronze

Job `supabase_to_bronze.py` thực hiện:

1. Truy vấn các collection run eligible trong cửa sổ.
2. Đọc manifest từ staging.
3. Xác minh SHA-256 manifest với database.
4. Đối chiếu source, run, giờ, attempt, trạng thái và số lượng target.
5. Kiểm tra định danh target không trùng, object path đúng source/run.
6. Xác minh SHA-256 raw object.
7. Copy nguyên bytes lên MinIO và kiểm tra lại object đích.
8. Ghi metadata, ingestion manifest và checkpoint.

Một khác biệt triển khai: audit chọn attempt mới nhất mỗi giờ để đánh giá coverage, nhưng **Bronze đọc tất cả attempt eligible** trong cửa sổ. Bronze không dùng kết quả audit làm danh sách run đã chốt.

### 7.3. Cấu trúc đầu ra

```text
s3a://lakehouse/bronze/<source>/<dataset>/
  ingestion_date=<date>/batch_id=<id>/
    files/
    _file_metadata/
    _ingestion_manifest/
    supabase_checkpoint.json
```

| Source | Dataset |
| --- | --- |
| `waqi` | `live` |
| `api_ninjas` | `province_air_quality` |

`_file_metadata` lưu đường dẫn, kích thước, SHA-256 và thông tin ingestion. `_ingestion_manifest` lưu tổng số file, bytes và fingerprint tập đầu vào; `_SUCCESS` đánh dấu commit. Checkpoint ghi nhận cửa sổ, batch và run đã xử lý.

Bronze không parse lại để biến đổi response, không đổi đơn vị và không tính AQI. Khi replay batch đã hoàn tất, fingerprint và metadata phải khớp. Cùng batch ID nhưng tập đầu vào thay đổi sẽ bị từ chối.

## 8. Lớp Silver

Job `supabase_bronze_to_silver.py` đọc Bronze đã commit, xác minh bytes/hash, ghép raw với manifest và chuẩn hóa target `valid` hoặc `partial`. Target thất bại hoặc không có raw được phản ánh bằng quality issue.

### 8.1. Các bảng dùng chung

| Bảng | Chức năng |
| --- | --- |
| `dataset` | Đăng ký source và dataset |
| `ingestion_run` | Theo dõi logical run, attempt, trạng thái và số dòng |
| `variable` | Định nghĩa biến, measurement kind và đơn vị |
| `data_quality_issue` | Ghi lỗi và cảnh báo truy vết |
| `admin_unit`, `admin_boundary` | Dữ liệu hành chính phục vụ ánh xạ không gian |

### 8.2. WAQI

Các bảng đầu ra:

| Bảng | Nội dung |
| --- | --- |
| `waqi_station` | Thông tin trạm |
| `waqi_station_source` | Ánh xạ định danh trạm nguồn |
| `waqi_station_variable` | Khả năng cung cấp biến của trạm |
| `waqi_hourly_observation` | AQI tổng và metadata quan trắc |
| `waqi_hourly_measurement` | Giá trị từng biến dạng long format |

Khóa logic observation là `(dataset_id, station_id, observation_time_utc)`; measurement thêm `variable_id`.

Thời điểm quan trắc lấy từ `data.time.iso` trong payload. Thời điểm gọi API được lưu riêng ở `collected_at_utc`. UID được đối chiếu với `data.idx` để tránh gán response cho sai trạm.

Silver lưu AQI tổng, chất chi phối, IAQI của PM2.5, PM10, CO, NO2, SO2, O3 và các biến thời tiết được hỗ trợ. IAQI là `pollutant_aqi`, đơn vị `AQI`, không phải nồng độ.

Khi nhiều snapshot trong cùng batch có cùng trạm và thời điểm quan trắc, code chọn bản có `collected_at_utc` mới nhất theo thứ tự xác định. Tất cả raw version vẫn còn ở Bronze.

### 8.3. API Ninjas

| Bảng | Nội dung |
| --- | --- |
| `province_air_quality_location` | Điểm truy vấn, tỉnh được ánh xạ và chất lượng ánh xạ |
| `province_air_quality_hourly_observation` | Snapshot AQI tổng theo giờ |
| `province_air_quality_hourly_measurement` | AQI và concentration theo từng chất |

Khóa logic observation là `(dataset_id, proxy_location_id, snapshot_hour_utc)`; measurement dùng `(observation_id, variable_id)`.

Theo adapter hiện tại:

```text
snapshot_hour_utc = scheduled_hour_utc trong manifest
```

API Ninjas không có thời điểm quan trắc thực tế được xác nhận; trường actual observation time ở Gold giữ `NULL`.

Mỗi location có `spatial_representation=city_proxy`: điểm truy vấn của một thành phố dùng làm đại diện tham khảo, không phải trung bình toàn tỉnh. Silver chuẩn hóa tên tỉnh, yêu cầu ánh xạ duy nhất và kiểm tra điểm với polygon hành chính EPSG:4326. Điểm ngoài ranh giới tối đa 250 m có thể được chấp nhận với cảnh báo; xa hơn làm job thất bại.

AQI và concentration là hai measurement kind riêng. Concentration chưa xác nhận đơn vị được giữ ở giá trị native, không tự chuẩn hóa để tính VN_AQI.

### 8.4. Partition và kiểm soát ghi

Các bảng observation/measurement của hai nguồn partition theo tháng timestamp tương ứng, sử dụng Iceberg format v2 và Parquet nén Zstandard.

Silver dùng khóa logic và MERGE. Logical run đã thành công được bỏ qua khi chạy lại. Nếu khóa tồn tại nhưng các trường được kiểm tra có giá trị mâu thuẫn, `merge_checked()` có thể ghi lỗi fatal và từ chối cập nhật; không thể hiểu mọi correction đều tự ghi đè.

## 9. Lớp Gold

Hai nhánh dùng `spark/jobs/gold/supabase_live.py`, với source khác nhau và cùng đích:

```text
schema:  gold
channel: provider_air_quality
```

Gold chỉ dùng observation thuộc Silver ingestion run có trạng thái `succeeded`.

### 9.1. Mô hình phân tích

| Bảng | Vai trò |
| --- | --- |
| `dim_location` | Trạm hoặc city proxy |
| `dim_air_quality_series` | Chuỗi theo dataset, location và chính sách diễn giải |
| `dim_metric` | Chất ô nhiễm, measurement kind, đơn vị |
| `bridge_source_variable_metric` | Ánh xạ biến nguồn sang metric |
| `dim_aqi_method` | Scheme và chính sách chỉ số |
| `fact_aqi_hourly` | AQI tổng theo series/slot giờ |
| `fact_aqi_pollutant_hourly` | Chỉ số từng chất theo series/slot giờ |
| `mart_air_quality_hourly` | Dữ liệu phục vụ truy vấn |
| `mart_source_quality_daily` | Độ phủ và chất lượng theo ngày/chất |

Nếu WAQI có nhiều thời điểm quan trắc trong một giờ, Gold chọn thời điểm quan trắc mới nhất, sau đó xét thời điểm thu thập và định danh để ổn định kết quả. Với API Ninjas, slot giờ đi theo giờ lập lịch.

### 9.2. Ba đồng hồ thời gian

| Trường thời gian trong fact provider | WAQI | API Ninjas |
| --- | --- | --- |
| `observed_at_utc` | Thời điểm thực tế do provider trả về | `NULL` |
| `scheduled_at_utc` | Để `NULL` trong adapter Gold này | Giờ lập lịch |
| `collected_at_utc` | Thời điểm thu thập | Thời điểm thu thập |
| `hour_start_utc` | Slot chứa thời điểm quan trắc | Slot giờ lập lịch |

Slot giờ là nhãn phân tích, không khẳng định phép đo là trung bình giờ.

### 9.3. Semantics AQI

Nhánh này bảo toàn chỉ số provider:

- `aqi_origin=provider`.
- `aqi_provider=waqi` hoặc `api_ninjas`.
- Scheme riêng: `waqi-provider-reported-v1` hoặc `api-ninjas-provider-reported-v1`.
- WAQI mang profile `station_reference`; Ninjas mang profile `proxy_estimate`.

Job không tính lại VN_AQI, không biến IAQI thành concentration và không gán city proxy thành trung bình toàn tỉnh. Category/color của provider hiện được để trống trong các row builder liên quan, tránh áp dụng ngầm thang phân loại khác.

Channel `provider_air_quality` tách biệt với channel `air_quality` của nhánh CAMS.

### 9.4. Validation và publication

Quy trình công bố:

1. Ghim snapshot của từng bảng Silver đầu vào.
2. Sinh release ID từ snapshot, contract, phạm vi thời gian, channel và code.
3. Ghi các bảng đầu ra theo release ID.
4. Kiểm tra khóa không trùng/NULL, số observation, sáu component mỗi observation và tính nhất quán mart.
5. Kiểm tra contract provider và cardinality location/series.
6. Xác nhận các snapshot Silver đầu vào không đổi trong quá trình build.
7. Đăng ký release và cập nhật timeline/con trỏ phục vụ.

Các bảng điều khiển gồm `gold_release`, `gold_timeline`, `gold_timeline_current` và `gold_current_release`.

Timeline giữ lịch sử theo khoảng thời gian và compatibility của nhóm dữ liệu. Publish Ninjas sau WAQI không đồng nghĩa xóa toàn bộ WAQI. Với truy vấn lịch sử, cần dùng cơ chế timeline phù hợp thay vì chỉ đọc một release gần nhất.

## 10. Retry, replay và giới hạn vận hành

| Tầng | Cơ chế |
| --- | --- |
| Audit | Retry để chờ run cloud hoàn tất; báo coverage thiếu |
| rclone | Retry truyền object và copy lại vào staging cùng batch |
| Bronze | Kiểm tra hash/fingerprint; từ chối đầu vào đổi dưới batch đã commit |
| Silver | Logical run thành công được skip; kiểm tra khóa và mâu thuẫn |
| Gold | Release ID ổn định; hỗ trợ replay release đã tồn tại và publication timeline |

Các cơ chế này hỗ trợ replay có kiểm soát. Không nên mô tả thành bảo đảm exactly-once xuyên suốt một pipeline streaming.

Các điểm cần chú ý:

1. **Độ trễ theo ngày:** dữ liệu trong ngày chờ lần chạy 00:30 hôm sau, cộng thời gian xử lý và retry.
2. **Thành công không đồng nghĩa đủ 24 giờ:** ngưỡng mặc định cho phép thiếu tới 23 giờ mỗi source.
3. **Phụ thuộc giữa hai nguồn:** Ninjas Silver lỗi sẽ chặn bước WAQI Gold trong DagRun hiện tại.
4. **Audit không chốt tập run cho Bronze:** audit và Bronze đọc database riêng, với chính sách attempt khác nhau.
5. **Late arrival chưa được tự động giải quyết toàn diện:** run/object bổ sung sau khi Bronze commit có thể làm fingerprint thay đổi và bị từ chối dưới cùng batch ID.
6. **WAQI có ngày thu thập khác ngày quan trắc:** Bronze chọn theo lịch thu thập, Gold chọn theo thời điểm quan trắc. Observation đến muộn cho ngày trước không tự thuộc scope Gold của ngày đang chạy.
7. **Correction giữa batch có thể fail:** lựa chọn snapshot mới nhất trong batch không thay thế chính sách kiểm tra mâu thuẫn với Silver đã tồn tại.
8. **Pool không kiểm soát writer ngoài Airflow:** cần tránh host runner ghi đồng thời với các DAG.
9. **Backend phải chọn đúng channel:** code mặc định `GOLD_CHANNEL=air_quality`; cần cấu hình `provider_air_quality` để đọc nhánh này. Báo cáo chưa xác minh môi trường đang chạy.
10. **Catchup là bù interval lịch:** không tự bảo đảm sửa được tất cả dữ liệu đến muộn, thiếu target hoặc correction.

## 11. Điểm tài liệu cần thống nhất với code

| Nội dung | Kết quả đối chiếu |
| --- | --- |
| Giờ snapshot API Ninjas | Có tài liệu nói cắt `collected_at_utc` về đầu giờ; adapter hiện lấy `scheduled_hour_utc` từ manifest |
| Ý nghĩa `ingestion_date` | Mô tả chung có chỗ gọi là ngày UTC nạp; daily DAG thực tế lấy ngày kết thúc cửa sổ theo Việt Nam |
| Chọn attempt | Audit chọn attempt eligible mới nhất mỗi giờ; Bronze đọc toàn bộ attempt eligible |
| Trạng thái dữ liệu thực tế | Các nhận xét trong tài liệu về việc chưa có collection thật không thay thế kiểm tra production tại thời điểm hiện tại |

Khi viết tài liệu triển khai, nên mô tả theo hành vi code hiện tại và ghi riêng kết quả kiểm chứng production nếu thực hiện sau này.

## 12. Kết luận

Kiến trúc hiện tại có thể mô tả là: **thu thập API định kỳ theo giờ trên Supabase, đồng bộ cloud–local theo ngày, xử lý Medallion bằng Spark/Iceberg và công bố lịch sử AQI provider qua Gold**.

Thiết kế tập trung vào giữ nguyên raw, kiểm chứng manifest/hash, truy vết nguồn và phân biệt rõ AQI provider với chỉ số tự tính. Các giới hạn đáng chú ý nằm ở độ trễ daily batch, ngưỡng coverage mặc định, phụ thuộc giữa nguồn và quy trình xử lý late arrival/correction.

## 13. Mã nguồn và tài liệu tham chiếu

- [DAG Supabase daily](../../airflow/dags/supabase_daily_to_gold.py)
- [Cửa sổ ngày và cấu hình](../../airflow/dags/lakehouse_config.py)
- [Operator, audit và health check](../../airflow/dags/lakehouse_airflow.py)
- [Script rclone](../../spark/jobs/bronze/rclone_supabase_day.sh)
- [Supabase → Bronze](../../spark/jobs/bronze/supabase_to_bronze.py)
- [Bronze → Silver](../../spark/jobs/silver/supabase_bronze_to_silver.py)
- [Các hàm dùng chung Silver](../../spark/jobs/silver/common.py)
- [Schema Silver](../../lakehouse/silver/silver.sql)
- [Silver → Gold provider](../../spark/jobs/gold/supabase_live.py)
- [Provider AQI row builders](../../spark/jobs/gold/provider_aqi.py)
- [Gold runtime](../../spark/jobs/gold/runtime.py)
- [Gold publication](../../spark/jobs/gold/publication.py)
- [Gold timeline](../../spark/jobs/gold/timeline.py)
- [Schema Gold](../../lakehouse/gold/gold.sql)
- [Contract WAQI](../../lakehouse/gold/contracts/waqi-live-provider-v1.json)
- [Contract API Ninjas](../../lakehouse/gold/contracts/api-ninjas-provider-v1.json)
- [Cấu hình backend](../../backend/app/core/config.py)
- [Docker Compose](../../docker-compose.yml)
- [Supabase README](../supabase/README.md)
- [Hướng dẫn Airflow daily](../airflow/daily-supabase-pipeline.md)
- [Thiết kế lưu trữ](3.7-thiet-ke-luu-tru-du-lieu.md)
- [Phân tích dữ liệu đầu vào](3.2-phan-tich-du-lieu-dau-vao.md)
