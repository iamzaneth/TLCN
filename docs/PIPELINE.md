# Luồng xử lý dữ liệu

## Toàn cảnh

```mermaid
flowchart TD
    L[Landing: GRIB / CSV / JSON] --> B[Bronze: byte nguồn bất biến + manifest]
    C[Collector WAQI / API Ninjas] --> S[Supabase: finalized runs + raw objects]
    S --> A[Daily acquisition: kiểm inventory và checksum]
    A --> B
    B --> SL[Silver nguồn: nessie.silver]
    SL --> AD[Adapter đọc snapshot và provenance]
    AD --> SC[Silver chuẩn hóa: nessie.aq_silver]
    SC --> G[Gold: AQI / metric stage / dimension / fact]
    G --> V[Kiểm tra scope, khóa, quan hệ, quality và snapshot]
    V --> P[Publication registry + current history pointer]
    P --> T[Trino: đọc đúng các snapshot đã ghim]
    T --> API[FastAPI: HistoryRepository]
    API --> UI[Dashboard: lịch sử / chuyên gia / quản lý]
    S --> LIVE[Live API: đọc Supabase độc lập]
    LIVE --> UI
```

Mã điều phối chính: [run.py](../spark/jobs/lakehouse/run.py),
[lakehouse_workflows.py](../airflow/dags/lakehouse_workflows.py) và các adapter
`spark/jobs/lakehouse/legacy_*.py`. Cả hai DAG dùng Silver nguồn rồi chuyển sang
`aq_silver` trước khi dựng Gold; namespace `silver` vẫn có vai trò trong pipeline.

## Landing → Bronze → Silver

`landing_batch_to_gold` là DAG chạy thủ công, luôn xử lý cả năm dataset:
CAMS, WAQI CSV, Climate TRACE, dữ liệu hành chính và ranh giới tỉnh. Có hai
TaskGroup `landing_to_bronze` và `bronze_to_silver`, mỗi nhóm có năm task nguồn.
Trong Silver, nguồn hành chính được xử lý trước nguồn ranh giới tỉnh.

Bronze giữ byte nguồn, SHA-256 và manifest. Các job Silver nguồn chuẩn hóa
cấu trúc, ghi `ingestion_run`/data quality và giữ lineage. Adapter chỉ nhận run
thành công, kiểm tra nguồn/batch rồi capture snapshot dùng xuyên suốt build.
Mirror chưa hoàn tất được giữ lại; retry dùng bản hợp lệ hoặc attempt mới.

CAMS Landing hiện chia theo `{biến}/{năm}.grib`. Bộ chọn chỉ lấy các năm cần
cho khoảng UTC, gồm năm đệm nếu cửa sổ tính toán vượt năm. Bronze lưu nguyên
file năm; Silver đọc từng nhóm 20 biến và cắt timestamp theo khoảng cần thiết.
Chạy một ngày vẫn có thể phải đọc/kiểm tra file cả năm.

## Silver chuẩn hóa → Gold

Adapter CAMS chuyển cube rộng nguồn thành cube dài theo metric; WAQI,
emissions và geography chuyển về quan trắc/định danh/geometry thống nhất.
Provider giữ toàn bộ revision và reporting scope trước khi chọn revision hợp
lệ, không chỉ dùng bản tóm tắt latest của Silver nguồn.

Gold tính AQI giờ/ngày, coverage, tổng hợp tháng/năm và stage metric; sau đó
project tám dimension, chín fact phân tích. Phát thải, IAQI và nồng độ có fact
riêng. `stg_metric_period` là đầu vào projection nội bộ.

Gold CAMS chia chunk 14 ngày mặc định, cho phép 1–31 ngày/chunk. Trên đường
build theo DAG, reconcile fact giờ được giới hạn theo ngày chunk; các tổng hợp
được tính lại theo năm lịch bị ảnh hưởng để giữ correction/deletion. Kiểm tra
toàn bảng và quan hệ được thực hiện trước activation. Đệm thời gian phục vụ
nội suy/cửa sổ AQI được xử lý riêng, không cắt theo ranh giới chunk một cách mù.

## Hai DAG

| DAG | Lịch / nguồn | Hành vi chính |
| --- | --- | --- |
| `landing_batch_to_gold` | Thủ công, Landing tĩnh | Bronze → Silver nguồn → Gold nguồn tĩnh → các chunk CAMS → validate/publish |
| `supabase_daily_to_gold` | 00:30 Asia/Ho_Chi_Minh, `catchup=True` | Stage finalized API runs → lease → đồng bộ geography → provider Bronze/Silver/Gold → validate/publish |

Daily DAG bắt đầu theo `AIRFLOW_SUPABASE_START_DATE`. Ngày nghiệp vụ được đổi
thành đúng 24 prefix giờ UTC, có thể đi qua hai ngày UTC. Mặc định đối soát một
ngày; thứ Hai đối soát bảy ngày. Có thể chỉ định `business_date` và
`reconcile_days` từ 1 đến 7. DAG không trực tiếp bật collector gọi provider.

Cấu hình Spark mặc định từ planner/operator là `local[4]`, driver 2 GiB,
hai shuffle partition và AQE bật. `iceberg_writer` chỉ cho một writer;
`aq_active_build` và writer fence giữ lease cho cả build giữa hai DAG.

## Publication và đường đọc

Build ghi vào working heads nhưng chưa đổi dữ liệu độc giả đang thấy.
Mỗi scope phải được ghi vào inventory required/completed. Chỉ sau khi scope,
schema, khóa, quan hệ và snapshot hợp lệ, hệ thống tạo publication với 28 data
snapshot pins: 10 bảng `aq_silver` và 18 bảng Gold. `publication` lưu registry;
`current` trỏ channel `history` tới publication đã kích hoạt.

Backend đối chiếu pointer với registry, rồi truy vấn bảng vật lý bằng
`FOR VERSION AS OF`. Candidate chưa kích hoạt, pin thiếu/hết hạn hoặc manifest
không hợp lệ không được phục vụ. Trước publication đầu tiên, API trả
`history_not_initialized`; không tự thay lịch sử bằng sample hoặc Live.
Live tiếp tục đọc Supabase qua dịch vụ riêng.

## Retry và phục hồi

Khi task lỗi, kiểm tra log và retry trong cùng DagRun để giữ build identity.
Không tiếp tục build qua phiên bản executable definition khác. Candidate lỗi
không làm pointer hiện tại chuyển sang dữ liệu dở dang.

Recovery/rollback chỉ dùng publication đã kích hoạt và còn đủ snapshot; retention
phải bảo vệ các registry entry được giữ. Không xóa snapshot, Bronze hoặc lease
để chạy lại. Chỉ nhả/thu hồi lease khi đã xác minh owner kết thúc và không còn
task/writer đang hoạt động. Thay đổi geography hoặc identity contract cần kế
hoạch rebuild phụ thuộc; không suy diễn mọi kiểu correction đều được hỗ trợ.

Xem [cấu hình và cách chạy từ đầu](RUN_FROM_SCRATCH.md),
[schema](LAKEHOUSE_SCHEMA.md), [dữ liệu](DATA.md) và [chạy dashboard](RUN_DASHBOARD.md).
