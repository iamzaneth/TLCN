# Bàn giao CAMS EAC4 — 13/11/2026

## Trạng thái hiện tại

- Nhánh `update-dag-v2`, HEAD `0e9af03` (`tách năm ra`) tại lúc bàn giao. Kiểm tra `git status` và diff trước khi sửa; workspace có thể đã đổi sau thời điểm này.
- Landing có 20 thư mục biến, mỗi thư mục chứa `2003.grib` đến `2025.grib`: tổng 460 tệp tại `data/landing/CAMS/EAC4/{biến}/{năm}.grib`.
- `landing_batch_to_gold` vẫn là DAG phân tầng Bronze → Silver legacy → Gold dimensional. File DAG không đổi trong commit tách năm; `resolve_landing` bắt buộc `legacy_silver=True`.
- DagRun 2024–2025 `manual__2026-11-13T11:11:43+07:00` đã publish thành công sau khi phục hồi riêng Gold chunk 48. Không cần chạy tiếp job này.

## Luồng và phạm vi dữ liệu

`airflow/dags/lakehouse_workflows.py` nhận khoảng ngày Việt Nam `[start_date, end_date)`, hoặc `period_type=year`/`month`; `chunk_days` mặc định 14, tối đa 31. Cấu hình `{}` vẫn là toàn phạm vi mặc định 2003-01-01 đến trước 2026-01-02, không phải một năm. DAG luôn xử lý các nguồn Landing; `publish_gold=false` dừng sau Silver. Ví dụ chạy hai năm 2024–2025:

```json
{"period_type":"date_range","start_date":"2024-01-01","end_date":"2026-01-01"}
```

`spark/jobs/lakehouse/cams.py:annual_sources` chỉ chọn các tệp năm cần cho khoảng UTC, kể cả năm kề trước nếu cần đệm 11 giờ ở ranh giới. Bronze lưu nguyên các tệp năm đã chọn. `legacy_workflow.py:cams_silver` tạo một batch 20 biến cho từng năm đã chọn; job Silver cắt timestamp theo phạm vi yêu cầu. Vì vậy chọn một năm không còn đọc tệp GRIB chứa toàn bộ lịch sử 2003–2025, nhưng vẫn đọc từ đầu tệp năm và kiểm tra tệp của năm đệm nếu có. Schema các tầng và Gold/API giữ nguyên.

Gold chạy từng chunk ngày. `legacy_cams.py:materialize_pinned` dựng cube đã pin từ Silver, sau đó `cams.compute` tính AQI; `analytics` cập nhật tổng hợp kỳ và `dimensional.materialize` cập nhật dim/fact. `run.py:validate` kiểm tra toàn bảng trước khi stage publication. Build chỉ activate sau khi các scope hoàn tất; không xóa Bronze, Silver, Gold, snapshot Iceberg, Nessie metadata hoặc lease để chạy lại.

## Lần chạy 2024–2025 và nút thắt Gold

- CAMS Bronze khoảng 59 giây; CAMS Silver khoảng 21 phút 38 giây (xử lý Spark khoảng 1.262 giây). Silver có ba batch năm do phạm vi và phần giờ đệm, không phải ba lần xử lý toàn lịch sử.
- Gold có 53 chunk 14 ngày; tổng thời lượng các chunk thành công khoảng 4 giờ 50 phút. Đây là **tổng task duration**, không phải wall time DAG. Tổng các task thành công khoảng 5 giờ 29 phút; wall time từ trigger 11:11 đến kết thúc 18:06 khoảng 6 giờ 55 phút, bao gồm lỗi và khoảng chờ phục hồi. Không dùng 5 giờ 29 phút như wall time không lỗi.
- Log Spark: chunk 0 `wall_seconds≈160`, `cams_gold_seconds≈80`; chunk 48 sau phục hồi `wall_seconds≈457`, `cams_gold_seconds≈92`. Hai phép cập nhật `fact_environmental_measurement` và `fact_pollutant_measurement` tăng từ khoảng 9+11 giây lên 84+102 giây. Phần tăng chủ yếu ở đối chiếu/ghi fact và kiểm tra dữ liệu tích lũy, không phải phép tính CAMS hay Silver.
- `dimensional.materialize` giới hạn fact theo `series_id` CAMS nhưng chưa giới hạn theo ngày chunk. `incremental.reconcile` so sánh tập mong muốn với toàn scope series bằng `EXCEPT ALL` và anti-join trước MERGE; `run.py:validate` đếm/kiểm tra khóa của toàn bộ bảng Silver/Gold sau mỗi chunk. Do bảng lớn dần, các chunk sau chậm hơn. `analytics.metric_aggregates` còn tính lại năm bị ảnh hưởng trong mỗi chunk. Schema star/dim/fact không bắt buộc phải xử lý rộng như vậy; phạm vi reconcile/validation là điểm cần đo và tối ưu.
- Gold chunk 48 (`2025-11-03` đến trước `2025-11-17`) lỗi `OutOfMemoryError: Java heap space` với driver 2 GiB. Script `scripts/retry_cams_gold_chunk_48.py` đã được dùng để nâng riêng command của chunk này lên 4 GiB và clear chunk 48 cùng các task downstream; 52 chunk thành công được giữ nguyên. Chunk 48 và `validate_and_publish` sau đó thành công. Script có guard chỉ dành cho DagRun đã failed nên **không chạy lại trên DagRun đã success**.

## Việc còn lại cho phiên sau

### Thay đổi Gold sau bàn giao

Đường CAMS Gold trong build có `--build-id` nay đối chiếu fact hourly theo
khoảng ngày Việt Nam `[start_date, end_date)`, fact tổng hợp theo toàn năm lịch bị ảnh
hưởng và fact chất lượng theo ngày chunk. Phạm vi năm giữ việc sửa/xóa các bản
ghi daily/monthly/yearly khi một chunk được tính lại. Kiểm tra toàn bảng và
quan hệ dim/fact được thực hiện một lần tại `validate_and_publish`, trước khi
publication pointer được kích hoạt. Các đường chạy độc lập và nguồn khác vẫn
kiểm tra như trước. Chưa có benchmark cùng dữ liệu trước/sau để định lượng
mức cải thiện.

1. Benchmark trước/sau trên build cách ly, profile tách `cams_gold_seconds`, `metric_aggregates`, từng bảng fact trong `dimensional_changes` và `validate`. Xác minh chi phí đọc Iceberg, MERGE, file/snapshot và RAM.
2. Kiểm chứng bằng Spark rằng phạm vi đối chiếu mới giữ đúng correction, deletion, halo, retry và publication; so sánh hai chiều với projection toàn bộ và kiểm tra query API.
3. Có một lần chạy hai năm thành công nhưng chưa có benchmark trước/sau cùng phạm vi, cùng trạng thái bảng, nên chưa thể nói tốc độ cải thiện hoặc suy giảm chính xác bao nhiêu lần. Không ngoại suy toàn lịch sử từ 53 chunk.

Hướng dẫn trigger hiện hành: [BACKFILL](operations/BACKFILL.md). Báo cáo benchmark GRIB cũ: [LEGACY_PIPELINE_TIMING](operations/LEGACY_PIPELINE_TIMING.md); số liệu đó đo trên archive nhiều năm và không đại diện cho đường Silver tệp theo năm hiện tại.
