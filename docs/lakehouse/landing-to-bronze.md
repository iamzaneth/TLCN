# Landing → Bronze

[Danh mục tài liệu](../README.md) · [Lệnh pipeline](../operations/RUN.md)

Landing chứa file nguồn trên host tại `data/landing/`. Compose mount chỉ đọc vào
Spark ở `/opt/spark/work-dir/landing/`. Job
`spark/jobs/bronze/landing_to_bronze.py` chép nguyên bytes lên MinIO, giữ tên,
thư mục con, kích thước và SHA-256. Bronze không chuẩn hóa hay tính AQI.

## Dataset

| Giá trị `--dataset` | Định dạng | Silver adapter |
| --- | --- | --- |
| `CAMS/EAC4` | GRIB, 20 biến đồng bộ | `cams_bronze_to_silver.py` |
| `waqi/historical` | CSV AQI ngày | `waqi_bronze_to_silver.py` |
| `climate_trace/climate_trace_vietnam` | CSV phát thải | `climate_trace_bronze_to_silver.py` |
| `reference/vietnam_administrative_divisions` | JSON/CSV/metadata | `admin_bronze_to_silver.py` |
| `reference/vietnamese-provinces-database` | JSON/GeoJSON/metadata | `admin_bronze_to_silver.py` |

WAQI/API Ninjas live dùng luồng [Supabase](../supabase/README.md), không thuộc
năm dataset Landing của DAG batch. `CAMS/EAC4` là tên dataset đăng ký trong DAG;
không thay nó bằng đường dẫn Parquet hoặc thư mục GRIB nghiên cứu khác.

## Batch và manifest

```text
s3a://lakehouse/bronze/cams/eac4/ingestion_date=<UTC-date>/batch_id=<id>/
├── files/                         # file gốc
├── _file_metadata/                # metadata Parquet, size và SHA-256
└── _ingestion_manifest/           # manifest JSON và _SUCCESS
```

`_file_metadata` giữ đường dẫn nguồn, file format, size/hash, batch/date và object
đích. Chỉ batch có `_ingestion_manifest/_SUCCESS` mới hoàn tất và được Silver
đọc. Bronze là raw objects cùng sidecar; chưa phải bảng Iceberg/Nessie.

Mỗi batch mới là snapshot đầy đủ dataset. Retry cùng `batch_id` và
`ingestion_date` kiểm tra lại object đã có, chỉ tiếp tục phần còn thiếu. Nếu bytes
nguồn khác batch đã ghi, job dừng; dùng batch mới cho input đã sửa. Ngày là UTC,
không phải ngày báo cáo Gold theo Việt Nam.

## Chạy và kiểm tra

Từ repository root, khi Spark/MinIO đã sẵn:

```bash
docker compose exec -T spark-master /opt/spark/bin/spark-submit \
  --master 'local[1]' --driver-memory 512m \
  /opt/spark/work-dir/jobs/bronze/landing_to_bronze.py \
  --dataset waqi/historical --check-only
```

`--check-only` kiểm tra inventory local, không ghi MinIO. Để nạp đủ năm dataset
và giữ batch identity qua Silver, dùng [RUN.md](../operations/RUN.md#landing--bronze).
Tìm `FILE_PROGRESS` và xác nhận manifest hoàn tất trong log hoặc MinIO Console.

Airflow `landing_batch_to_gold` tạo child batch cho từng dataset từ DagRun.
Mặc định DAG publish cả Gold; đặt `publish_gold=false` nếu chỉ muốn đến Silver.
Host runner `run_medallion.py` kiểm kê đệ quy, giữ checkpoint theo nội dung và
báo rõ dataset thiếu adapter/input; xem lệnh trong RUN.
