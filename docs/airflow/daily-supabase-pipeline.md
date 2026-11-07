# Điều phối pipeline bằng Airflow

[Danh mục tài liệu](../README.md) · [Chạy hạ tầng](../operations/RUN.md)

Airflow 2.10.5 dùng LocalExecutor và PostgreSQL metadata. Các Spark task chạy
bằng DockerOperator qua `docker-proxy`, dùng image
`air-quality-spark:3.5.4-iceberg-1.7.1`; mỗi task có container riêng. Code, config,
DDL và dữ liệu nguồn được mount qua các named bind volumes của Compose.

## Khởi động và kiểm tra

Từ repository root, sau khi chuẩn bị `.env` và dữ liệu:

```bash
docker compose up -d --build
docker compose ps -a
docker compose exec -T airflow-scheduler airflow dags list-import-errors
docker compose exec -T airflow-scheduler airflow dags list
docker compose exec -T airflow-scheduler airflow pools list
```

Mở [http://localhost:8080](http://localhost:8080), đăng nhập bằng
`AIRFLOW_ADMIN_USER`/`AIRFLOW_ADMIN_PASSWORD` trong `.env`. DAG mới tạo mặc định
paused. Pool `bronze_sync` có 2 slots, `iceberg_writer` có đúng 1 slot. Các host
runner không dùng pool; giữ chúng dừng khi DAG đang ghi dữ liệu.

## Các DAG hiện có

| DAG | Lịch | Phạm vi |
| --- | --- | --- |
| `landing_batch_to_gold` | Manual | Năm dataset Landing, nhánh CAMS và native |
| `silver_cams_to_gold` | Manual | Chỉ CAMS Silver → Gold, có tùy chọn reset |
| `supabase_daily_to_gold` | `30 0 * * *`, Asia/Ho_Chi_Minh | WAQI/API Ninjas của ngày Việt Nam trước đó |

### Landing batch

`landing_batch_to_gold` fan-out năm dataset trong `CAMS`, `climate_trace`,
`waqi`, `reference` qua Bronze/Silver. Hai dataset hành chính được xử lý riêng.
Sau khi đủ năm Silver thành công, job native và các chunk CAMS Gold được chạy
qua pool một writer.

**Trigger rỗng `{}` chạy toàn archive hiện cấu hình**, gồm full Silver và CAMS
Gold `[2003-01-01, 2026-01-02)`, chunk 14 ngày. Mặc định nằm trong
`DEFAULT_FULL_RUN_CONF` của
[landing_batch_to_gold.py](../../airflow/dags/landing_batch_to_gold.py).
Scope ngày chỉ giới hạn Gold, không giới hạn job CAMS Silver.

Chỉ nạp đến Silver:

```bash
docker compose exec -T airflow-scheduler airflow dags unpause landing_batch_to_gold
docker compose exec -T airflow-scheduler airflow dags trigger landing_batch_to_gold \
  --conf '{"publish_gold": false}'
```

Nạp đủ năm dataset rồi công bố Gold cho scope một ngày, dùng cấu hình sau trong
Trigger DAG → Configuration:

```json
{
  "publish_gold": true,
  "gold": {
    "start_date": "2003-01-03",
    "end_date": "2003-01-04",
    "chunk_days": 1
  }
}
```

Ngày là lịch Việt Nam, end exclusive. Overrides `gold` được merge với mặc định,
gồm dataset ID CAMS hourly. Batch/date derive từ DagRun; retry/Clear cùng run giữ
identity, trigger run mới tạo batch mới. Log `FILE_PROGRESS` cho biết từng file.

### CAMS Silver → Gold

`silver_cams_to_gold` dùng dataset `EAC4-hourly-v1` có sẵn trong Silver, contract
`cams-eac4-hourly-model-v2.json`, tự chia chunks và refresh daily serving.
Không chạy lại Landing/Bronze/Silver.

**Trigger rỗng mặc định `schema=gold`, `reset_cams=true`, `chunk_days=14`**, tự
phát hiện toàn scope Silver thành công. Reset dọn toàn bộ CAMS trong namespace
được chọn ngay cả khi chỉ yêu cầu dựng lại một phần ngày. Dùng cấu hình
`reset_cams=false` để publish thêm scope mà giữ các release hiện có:

```bash
docker compose exec -T airflow-scheduler airflow dags unpause silver_cams_to_gold
docker compose exec -T airflow-scheduler airflow dags trigger silver_cams_to_gold \
  --conf '{"schema":"gold","reset_cams":false,"start_date":"2003-01-03","end_date":"2003-01-04","chunk_days":1}'
```

Xem [hướng dẫn CAMS rebuild](../../lakehouse/gold/AIRFLOW_REBUILD.md) để kiểm tra
preflight, reset, retry và scope. Contract model v2 tính sáu chất, giữ AQI mô
hình riêng với VN_AQI tham chiếu.

### Supabase daily

`supabase_daily_to_gold` chạy 00:30 mỗi ngày, lấy ngày lịch Việt Nam trước đó,
không lấy nguyên folder ngày UTC. Nó tạo chính xác 24 prefix giờ UTC để rclone
đồng bộ từ Supabase Storage sang `data/supabase-sync/`.

```text
resolve window → service/S3 checks → audit collection runs
  → rclone từng source → Bronze → Silver → provider Gold → complete
```

WAQI dùng `waqi/live`; API Ninjas dùng `api_ninjas/province_air_quality`.
Hai nhánh publish channel `provider_air_quality`, không thay CAMS `air_quality`.
Mỗi source giữ observation/scheduled/collection clocks độc lập.

DAG `catchup=True`, `max_active_runs=1`, bắt đầu từ
`AIRFLOW_SUPABASE_START_DATE` (mặc định `2026-11-05`). Khi unpause, các khoảng
lịch còn thiếu từ ngày này có thể được tạo. Cấu hình credentials và audit gate
trong [Supabase README](../supabase/README.md) trước khi bật lịch:

```bash
docker compose exec -T airflow-scheduler airflow dags unpause supabase_daily_to_gold
```

Cửa sổ daily lấy từ `data_interval_end`. Khi trigger thủ công, có thể nhập
`{"business_date": "2026-11-05"}` để chọn ngày dữ liệu; để trống thì dùng ngày
theo lịch. Run tự động đầu tiên xử lý ngày 05/11 lúc 00:30 ngày 06/11.

## Theo dõi và retry

```bash
docker compose logs --tail=100 airflow-scheduler docker-proxy
docker compose exec -T airflow-scheduler airflow dags list-runs -d silver_cams_to_gold
docker compose exec -T airflow-scheduler airflow dags pause supabase_daily_to_gold
```

Trong Grid/Graph, xem task log và Clear đúng task lỗi cùng downstream cần chạy
lại. Giữ DagRun khi retry để giữ batch identity. Không Clear task reset CAMS
trừ khi chủ động muốn dọn lại cả dữ liệu vừa dựng. Publish chỉ thành công sau
validation; task fail không phải publication mới.

Sau khi đổi `.env`/image, recreate Airflow:

```bash
docker compose up -d --build airflow-webserver airflow-scheduler docker-proxy
```

Code DAG mount từ host; chờ scheduler parse lại và kiểm tra import errors. Nếu
lỗi quyền staging, kiểm tra `LAKEHOUSE_DATA_USER` khớp UID/GID chủ thư mục và
named volume `air-quality-airflow-supabase-sync` trỏ đúng `data/supabase-sync`.
Nếu lỗi DockerOperator, kiểm tra proxy/image/network `lakehouse-net`; nếu lỗi
Iceberg/S3, kiểm tra Nessie, MinIO, AWS region và source snapshot trong log.
