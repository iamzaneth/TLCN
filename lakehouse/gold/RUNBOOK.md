# Vận hành Gold

[Mô tả Gold](../../docs/lakehouse/GOLD.md) · [Schema](SCHEMA.md) ·
[Lệnh pipeline](../../docs/operations/RUN.md#silver--gold)

Lệnh Bash chạy từ repository root, trên stack Compose đã sẵn. Mọi writer phải
chạy tuần tự; không chạy host runner đồng thời với Airflow Silver/Gold tasks.

## Chạy và backfill

`scripts/run_gold.py` nhận dataset ID, scope ngày Việt Nam `[start,end)` và tự
chia chunks. Job `spark/jobs/gold/run.py` mặc định contract
`cams-eac4-hourly-model-v2.json`; schema `gold`, channel `air_quality`.

```bash
python3 scripts/run_gold.py \
  --schema gold --channel air_quality \
  --dataset-id 5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f \
  --contract /opt/spark/work-dir/lakehouse/gold/contracts/cams-eac4-hourly-model-v2.json \
  --start-date 2003-01-03 --end-date 2003-01-04 --chunk-days 1
```

Chọn scope có dữ liệu Silver `succeeded`. Runner dùng driver 2 GiB, `local[1]`;
log dưới `reports/gold/`. `--chunk-days` mặc định 7, cho phép 1–31; collect guard
có thể cần chunk nhỏ hơn. Host runner cần Python 3 và Docker, dùng `fcntl` nên
chạy trên Linux/WSL. Runner không tự reset namespace.

Dùng `--schema gold_test_<name>` cho smoke riêng biệt. `--allow-validation`
không phải cờ cho input production; `--fixture` yêu cầu cả input/output namespaces
bắt đầu bằng `gold_test`. Normalized adapter cần `--adapter normalized_hourly`,
`--silver-schema` và explicit `--contract`; production còn cần contracts đã
review với intervals, units, metric policies và spatial coverage phù hợp.

## Replay và correction

Release identity bao gồm input snapshots, code/DDL/contract và scope. Retry cùng
input đã đăng ký là replay; không rewrite immutable release. Nếu input/code
thay đổi, tạo release mới và validate lại trước khi publish.

Correction/deletion rebuild cả affected scope, gồm key không còn tồn tại.
PM NowCast có thể bị ảnh hưởng đến 11 giờ sau input đổi, O₃ rolling đến 7 giờ;
model derivation còn phụ thuộc endpoint. Dùng invalidation planners trong
`incremental.py` và `aqi/model.py`, rebuild đầy đủ ngày/halo liên quan rồi refresh
serving. Không chỉ upsert các row còn xuất hiện. Scope rỗng cần withdrawal rõ
ràng, không lùi về dữ liệu cũ để lấp.

## Publication và xử lý lỗi

Gold stage data → validate → release registry → immutable timeline → current
pointer. Historical reads resolve timeline một lần và dùng snapshot mapping.
`gold_current_release` chỉ mô tả một release/channel, không phải cả lịch sử.

- Lỗi trước registry: pointer cũ giữ nguyên; sửa input và retry.
- Lỗi giữa registry/timeline/pointer: retry cùng scope để recovery; kiểm tra
  parent/current timeline nếu đã có publication hoặc rollback khác.
- Không Clear task reset khi chỉ một mapped chunk lỗi. Clear chunk lỗi và
  downstream cần chạy lại theo [CAMS rebuild](AIRFLOW_REBUILD.md).

```bash
docker compose exec -T trino trino --execute 'SELECT channel, release_id FROM iceberg.gold.gold_current_release'
docker compose exec -T trino trino --execute 'SELECT channel, timeline_id FROM iceberg.gold.gold_timeline_current'
```

Không sửa snapshot map/manifest của release cũ. Method, geography hoặc unit
không tương thích cần lane riêng và lựa chọn rõ từ catalog/API.

## Refresh daily serving

Sau khi publish xong timeline cần phục vụ:

```bash
docker compose exec -T spark-master /opt/spark/bin/spark-submit \
  --master 'local[1]' --driver-memory 2g \
  /opt/spark/work-dir/jobs/gold/historical_projection.py \
  --schema gold --channel air_quality
```

Builder tạo `serve_air_quality_daily` và registry `gold_serving_manifest`, pin
snapshot theo timeline. Failure không chuyển registry sang dữ liệu dở. Timeline
chưa có projection tương ứng dùng canonical fallback. Monthly giữ sample-weighted
sum/count; không có AQI tháng. Projection concentration/reference không thay model
AQI facts.

## Rollback và withdrawal

Lấy timeline/lane thực từ `/api/gold/history/catalog` và immutable registry.
Thay các placeholder bằng identity/bounds đã kiểm tra trước khi chạy:

```bash
docker compose exec -T spark-master /opt/spark/bin/spark-submit \
  --master 'local[1]' --driver-memory 2g \
  /opt/spark/work-dir/jobs/gold/activate_release.py \
  --schema gold --timeline-id '<validated-timeline-id>'
```

Rollback khôi phục whole validated view. Replay release cũ không tự hủy explicit
rollback. `--release-id` còn được hỗ trợ cho release đã có mapping phù hợp.

Rút một scope/lane khỏi timeline:

```bash
docker compose exec -T spark-master /opt/spark/bin/spark-submit \
  --master 'local[1]' --driver-memory 2g \
  /opt/spark/work-dir/jobs/gold/manage_timeline.py --schema gold \
  --action withdraw --compatibility-id '<compatibility-id>' \
  --start '2003-01-03T00:00:00+07:00' --end '2003-01-04T00:00:00+07:00'
```

Bounds phải có offset và đúng VN midnight. Withdrawal dùng tombstone, không xóa
facts/snapshots và không fallback về release cũ. Refresh projection nếu cần.

## Retention và reset

Lệnh sau chỉ báo cáo retention, không expire snapshots hoặc purge file:

```bash
docker compose exec -T spark-master /opt/spark/bin/spark-submit \
  --master 'local[1]' --driver-memory 2g \
  /opt/spark/work-dir/jobs/gold/manage_timeline.py --schema gold --action retention
```

Giữ snapshots mà registry, timeline rollback, current pointers và source lineage
còn tham chiếu. Stage lỗi không tự được xem là orphan. Reset CAMS là thao tác
khác với withdrawal/rollback, dọn cả current CAMS publication trong namespace;
xem [AIRFLOW_REBUILD.md](AIRFLOW_REBUILD.md). Reset không thu hồi file vật lý.

## Dashboard và kiểm tra

Runtime mặc định `DASHBOARD_DATA_SOURCE=gold`, `GOLD_SCHEMA=gold`,
`GOLD_CHANNEL=air_quality`, `GOLD_TRINO_URI=http://127.0.0.1:8083`.
Xem [hướng dẫn FE/BE](../../docs/dashboard/run-dashboard.md) và
[scripts README](../../scripts/README.md) để cài và chạy các bộ kiểm tra.
Gold/Trino không sẵn sàng trả 503; không chuyển sang Parquet/sample.
