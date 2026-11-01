# Vietnam Air Quality Lakehouse

Dự án thu thập, chuẩn hóa và phân tích chất lượng không khí Việt Nam. Spark xử lý
Landing → Bronze → Silver → Gold; dữ liệu được lưu trên MinIO bằng Iceberg,
quản lý catalog bằng Nessie. Airflow điều phối pipeline. FastAPI đọc Gold đã
công bố qua Trino và cung cấp dữ liệu cho dashboard React User/Admin.

```text
Landing files ────────────────→ Bronze → Silver → Gold → Trino → FastAPI → React
Supabase → rclone staging ────↗                    ↑
                         Airflow điều phối các job Spark
```

Dashboard phục vụ 34 tỉnh/thành, nồng độ sáu chất ô nhiễm, AQI mô hình CAMS,
lịch AQI ngày và các chỉ số môi trường. Dữ liệu thiếu giữ NULL; chưa có
publication hợp lệ hoặc không kết nối được Trino thì API trả 503.

## Yêu cầu

- Linux/Bash hoặc WSL2; Docker Engine/Desktop và Docker Compose v2.
- Python 3.12 cho backend; Node.js 24 và npm cho frontend.
- File `.env` tại repository root; dữ liệu nguồn được cung cấp trong `data/landing/`.
  GRIB, dữ liệu cloud và dữ liệu đã xử lý không đi kèm một bản clone Git mới.

## Chạy nhanh

Chạy từ thư mục chứa `docker-compose.yml`. Chuẩn bị `.env` theo
[hướng dẫn cấu hình](docs/operations/RUN.md#1-chuẩn-bị).

```bash
mkdir -p data/landing data/supabase-sync airflow/logs
export LAKEHOUSE_DATA_USER="$(id -u):$(id -g)"
docker compose config --quiet
docker compose up -d --build
docker compose ps -a

python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

Hạ tầng mới cần được nạp dữ liệu và công bố Gold theo
[hướng dẫn pipeline](docs/operations/RUN.md#3-chạy-pipeline).
Nếu Gold đã có publication, mở hai terminal từ repository root:

```bash
# Terminal 1: FastAPI
DASHBOARD_DATA_SOURCE=gold GOLD_SCHEMA=gold GOLD_CHANNEL=air_quality \
GOLD_TRINO_URI=http://127.0.0.1:8083 PYTHONPATH=backend \
backend/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

```bash
# Terminal 2: frontend
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Mở [User dashboard](http://localhost:5173/user),
[Admin dashboard](http://localhost:5173/admin) hoặc
[API docs](http://localhost:8000/docs). Đổi `GOLD_TRINO_URI` nếu đã đổi
`TRINO_PORT` trong `.env`. Compose chạy hạ tầng Lakehouse; FE/BE chạy riêng.

## Tài liệu

| Nội dung | Hướng dẫn |
| --- | --- |
| Mục lục và kiến trúc | [docs/README.md](docs/README.md) |
| Cấu hình, khởi động, pipeline thủ công | [RUN.md](docs/operations/RUN.md) |
| Cài và chạy FE/BE, build, xử lý lỗi | [Dashboard](docs/dashboard/run-dashboard.md) |
| Ba DAG, lịch chạy và trigger | [Airflow](docs/airflow/daily-supabase-pipeline.md) |
| Dựng lại Gold từ Silver CAMS có sẵn | [CAMS rebuild](lakehouse/gold/AIRFLOW_REBUILD.md) |
| Nguồn dữ liệu, đơn vị và grain | [Từ điển dữ liệu](docs/data/data-dictionary.md) |
| Các script và lệnh kiểm tra | [scripts/README.md](scripts/README.md) |

## Thành phần

| Thành phần | Phiên bản/image trong dự án |
| --- | --- |
| Spark / Scala / Java | 3.5.4 / 2.12 / Temurin 11.0.31 |
| Iceberg | 1.7.1 |
| Nessie | 0.104.5 |
| Trino | 476 |
| Airflow / Python | 2.10.5 / 3.12 |
| PostgreSQL | 16.6, metadata Airflow |
| MinIO / MinIO Client | Chainguard `latest` / `latest-dev` |
| Frontend | React 19, TypeScript 6, Vite 8, Tailwind CSS 4, Leaflet |

Spark và Trino dùng chung catalog Nessie và bucket `lakehouse`. Bronze giữ file
gốc cùng manifest; Silver/Gold là bảng Iceberg. Iceberg là định dạng bảng,
không phải service Compose. JAR được đóng trong image Spark, xem
[spark/jars/README.md](spark/jars/README.md).

Dừng hạ tầng, giữ volumes dữ liệu:

```bash
docker compose down
```
