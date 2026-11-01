# Chạy lại riêng CAMS: Silver → Gold qua Airflow

AQI mô hình sáu chất v2 đã nghiệm thu một ngày thật, 2003-01-03 Việt Nam: 816 AQI giờ và 34 AQI ngày hợp lệ. Phần nồng độ vẫn giữ sáu chất và 14 biến môi trường. Đây chưa phải nghiệm thu toàn bộ lịch sử hoặc dashboard. Reference VN_AQI vẫn NULL với dữ liệu instantaneous CAMS; kết quả mô hình nằm riêng ở `fact_model_aqi_hourly` / `fact_model_aqi_daily`.

## DAG sử dụng

Mở Airflow `http://localhost:8080`, tìm **silver_cams_to_gold**, bật DAG rồi chọn **Trigger DAG → Configuration**. DAG vẫn manual/paused, schedule=None. **Trigger với cấu hình rỗng `{}` mặc định reset CAMS trong `gold` và dựng lại toàn bộ dataset CAMS thực tế trong Silver.** Không cần nhập khoảng ngày.

Không dùng `landing_batch_to_gold` cho việc này: DAG đó chạy cả Landing/Bronze/Silver và nhánh native. DAG mới chỉ gọi các job trong `jobs/gold/`, dùng contract `cams-eac4-hourly-model-v2.json`, gồm sáu chất ô nhiễm, 14 chỉ số môi trường và model AQI sáu chất (v2).

Luồng:

`check_lakehouse_services → validate_run → verify_silver_inputs → choose_reset → reset_cams_current/keep_current → build_commands → publish_cams_gold_chunks → refresh_daily_serving`

Các mapped chunks được chạy tuần tự. Pool `iceberg_writer` phải có một slot, và không chạy host Spark writer hoặc DAG Silver đồng thời. DAG dùng local[1], driver 2 GiB.

## Mặc định hiện hành khi Trigger không nhập JSON

- `schema`: **gold**.
- `reset_cams`: **true**.
- `chunk_days`: **14**.
- Dataset: CAMS EAC4-hourly-v1 thật, đủ **20 biến**, model AQI **V2 sáu chất**.
- `start_date` / `end_date`: tự lấy theo min/max timestamp của các record Silver thành công tại snapshot được chọn, rồi chuyển sang ngày Việt Nam.
- Hiện tại tự resolve thành `[2003-01-01,2026-01-02)`, **601 lô**. Đây là kết quả đọc catalog thực tế, không phải ngày kết thúc hardcode; dữ liệu mới sẽ được phát hiện ở lần Trigger sau.

Preflight chạy **trước reset**: kiểm tra dịch vụ, phiên bản dataset, mapping/đơn vị/QC của 20 biến, timestamp/grid, mỗi chunk có dữ liệu, giới hạn map của Airflow, pool một writer, khả năng đọc Spark/S3 và physical Gold schemas. Các bảng/cột còn thiếu được khởi tạo bằng migration cộng thêm trước khi dọn rows. Khác thứ tự cột do migration cũ được báo tương thích nếu tên/kiểu giống nhau; sai tên/kiểu vẫn chặn reset. Mỗi chunk kiểm tra snapshot CAMS đã chọn, tránh đọc lẫn phiên bản nguồn khi đang rebuild.

Hai ngày ở biên archive có thể thiếu halo/endpoint ngoài phạm vi nguồn. Nồng độ gốc vẫn được giữ; AQI thiếu điều kiện vẫn NULL với lý do, không tự lấp dữ liệu.

## Kiểm thử trước khi reset production

Ví dụ bảy ngày ở namespace mới; không tác động `gold`:

```json
{
  "schema": "gold_rebuild_cams_check7d",
  "dataset_id": "5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f",
  "start_date": "2003-01-03",
  "end_date": "2003-01-10",
  "chunk_days": 1,
  "reset_cams": false
}
```

Ngày theo Asia/Ho_Chi_Minh; end_date không bao gồm. Mỗi chunk tự đọc halo 11 giờ trước và endpoint ở cuối ngày; chỉ ghi facts trong scope. Bảy ngày ở đây là cấu hình gợi ý, chưa được chạy trong phiên chuẩn bị hướng dẫn này.

## Dọn CAMS cũ trong gold rồi dựng lại

Đã kiểm tra actual catalog: có **601 release CAMS**, phạm vi công bố từ `2002-12-31 17:00Z` đến `2026-01-01 17:00Z`, tức `[2003-01-01, 2026-01-02)` theo Việt Nam.

Có thể xem kế hoạch dọn trước; lệnh dưới đây mặc định **dry-run**, không xóa:

```bash
docker compose exec -T spark-master /opt/spark/bin/spark-submit \
  --master 'local[1]' --driver-memory 2g \
  /opt/spark/work-dir/jobs/gold/reset_cams.py --schema gold
```

Để chạy mặc định, chỉ cần Trigger với `{}`. JSON dưới đây là ví dụ tương đương cho phạm vi hiện tại; nếu ghi ngày tường minh thì phạm vi sẽ giữ cố định:

```json
{
  "schema": "gold",
  "dataset_id": "5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f",
  "start_date": "2003-01-01",
  "end_date": "2026-01-02",
  "chunk_days": 14,
  "reset_cams": true
}
```

**Tác động chính xác:**

- Dọn các rows thuộc release CAMS khỏi facts/marts/dimensions hiện hành và daily projection nếu có.
- Bỏ pointer, timeline, serving manifest và registry của các release CAMS cũ. Các bản đó không còn là rollback target được ứng dụng hỗ trợ.
- Giữ nguyên các bảng native WAQI/Climate TRACE và release/pointer native; nếu release hoặc timeline trộn CAMS và nguồn khác, reset từ chối thay vì xóa lẫn.
- Giữ nguyên Landing/Bronze/Silver. Không DROP namespace gold. Cache trọng số không chứa quan trắc được giữ để tái sử dụng.
- Chỉ dựng lại khoảng ngày đã nhập. **reset_cams=true luôn dọn toàn bộ CAMS hiện hành trong namespace, không chỉ phạm vi start/end.** Nếu nhập bảy ngày với schema=gold và reset=true, bạn sẽ chỉ còn dữ liệu CAMS bảy ngày sau khi chạy xong.

Trong khoảng reset → build, dữ liệu CAMS có thể tạm thời không khả dụng hoặc chỉ có các chunk đã hoàn tất. Nhánh native không bị reset. `chunk_days` giới hạn 1..14 để phù hợp guard thu thập province-hour trên driver. Cấu hình toàn lịch sử phía trên là hướng dẫn thao tác; phiên chuẩn bị này **không trigger nó**. Các ngày đầu/cuối archive có thể thiếu endpoint/halo; AQI phải giữ NULL khi không đủ điều kiện, không tự lấp dữ liệu.

## Xóa rows và giải phóng dung lượng là hai việc khác nhau

`reset_cams=true` dọn **bản dữ liệu hiện hành và các khai báo publish CAMS**, sau đó tính lại. Nó **không expire Iceberg snapshots và không xóa file MinIO**. Dữ liệu cũ có thể còn đọc được qua time travel trực tiếp khi snapshot vẫn được giữ.

Chưa có quy trình purge storage CAMS đã nghiệm thu. Không chạy `rm`, xóa folder MinIO, DROP cả gold hoặc expire mọi snapshot: các snapshot còn được nguồn khác/named refs/in-flight readers tham chiếu cần được kiểm tra trước. Nếu mục đích là thu hồi dung lượng vật lý, đó là bước retention riêng sau khi rebuild và đối chiếu tham chiếu; DAG này không tuyên bố đã xóa vật lý sạch mọi bản lịch sử.

## Theo dõi, chạy lại khi lỗi

- `reset_cams_current` ghi `CAMS_RESET_PLAN`, sau đó `CAMS_RESET_APPLIED`.
- Mỗi mapped chunk ghi `GOLD_PUBLISHED` hoặc `GOLD_REPLAY` và release/snapshot mapping.
- Khi chunk lỗi, sửa nguyên nhân rồi Clear **chunk lỗi và các task downstream**; không Clear/reset lại các chunk đã thành công.
- Nếu chủ động chạy lại task reset, phải Clear toàn bộ publish chunks và refresh downstream vì dữ liệu vừa dựng cũng thuộc CAMS và sẽ bị dọn.
- Chạy lại cùng đầu vào/code/scope mà reset=false là replay idempotent; không có `overwrite`, `force` hay `delete_old` flag ẩn.
- `refresh_daily_serving` phục vụ canonical concentration/reference marts. Nó chưa trộn model AQI vào reference projection; API/dashboard phải chọn đúng method khi đọc model facts.

Trino kiểm tra kết quả sau khi DAG hoàn tất:

```sql
SELECT method_version, count(*) slots, count(aqi) valid_slots
FROM iceberg.gold.fact_model_aqi_hourly GROUP BY method_version;

SELECT method_version, count(*) days, count(aqi) valid_days
FROM iceberg.gold.fact_model_aqi_daily GROUP BY method_version;

SELECT channel, release_id FROM iceberg.gold.gold_current_release;
```

Không dùng count toàn fact_hourly làm số ngày hay cộng sáu lần AQI overall lặp lại trong pollutant marts. Kiểm tra cả quality/missing_reason và input/output snapshot manifests.

## Bằng chứng chuẩn bị

- 25 Airflow config tests; 63 Gold tests + 58 subtests đạt.
- Cả ba DAG import được trên Airflow thật. Silver → Gold đã chạy toàn luồng qua DockerOperator với một ngày thật ở namespace test, gồm reset dữ liệu test đã tồn tại; chưa trigger DAG production.
- Job reset được dry-run và apply trên **gold_test_cams_reset_acceptance_20261031**, chỉ dùng bản sao nhỏ từ Gold thật. Đã kiểm tra Trino: CAMS series/model facts/serve rows/timeline/current release mục tiêu đều về 0; native record/pointer còn nguyên.
- So sánh trước/sau: production vẫn có 20.434 CAMS series rows, native/air_quality production pointers giữ nguyên. Không xóa CAMS trong gold ở phiên này.
- Đây là nghiệm thu thao tác reset trên bản sao giới hạn, không phải benchmark dọn 601 release hay nghiệm thu toàn DAG rebuild archive.

Nghiệm thu reset đã được tổng hợp trong [Airflow readiness](../../reports/gold/airflow_readiness/VALIDATION.md); log và báo cáo reset trung gian đã được dọn.

Readiness mới nhất: [reports/gold/airflow_readiness/VALIDATION.md](../../reports/gold/airflow_readiness/VALIDATION.md). Toàn bộ 601 lô chưa được chạy ở đợt kiểm tra này; smoke test một ngày không phải bảo đảm mọi lỗi dữ liệu/hạ tầng trong lần chạy dài đều không thể xảy ra.
