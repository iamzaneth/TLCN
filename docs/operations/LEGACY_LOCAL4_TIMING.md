# Đo local[1] và local[4] — 13/11/2026

Lượt đo tiếp theo giữ `local[4]` và đổi shuffle 2 → 4:
[LEGACY_PARTITIONS_TIMING.md](LEGACY_PARTITIONS_TIMING.md).

Chạy thêm đúng **một Spark application** với `local[4]`, không chạy full history.
Mẫu CAMS 28 ngày, hai chunk Gold 14 ngày; archive riêng 720 message/field, đủ 20 field và lưới 575 điểm, địa giới thật.

| Hạng mục | local[1] | local[4] | Tốc độ | Giảm thời gian |
| --- | ---: | ---: | ---: | ---: |
| Total Spark application | 298.89s | 217.38s | 1.37× | 27.3% |
| silver_cams | 36.30s | 30.70s | 1.18× | 15.4% |
| gold_chunk_1 | 108.17s | 72.94s | 1.48× | 32.6% |
| gold_chunk_2 | 116.53s | 75.26s | 1.55× | 35.4% |

Đỉnh container lấy mẫu: local[1] 3.99 GiB; local[4] 4.07 GiB. Gồm Spark master baseline/Python/JVM; không phải peak heap chính xác.

## Kiểm soát phép so sánh

- Spark xác nhận `master=local[4]`, `default_parallelism=4`, `driver_memory=2g`, `shuffle_partitions=2`.
- Hash mọi file Landing và Spark config giống baseline. Nội dung runtime lakehouse/aqi/Silver giống nhau; chỉ benchmark harness nhận master từ spark-submit và ghi cấu hình thực tế.
- Heap, shuffle partitions, khoảng ngày, hai chunk, physics/policies và địa giới giữ nguyên. Mỗi lượt dùng catalog/S3 riêng, hạ tầng cùng image trên cùng máy.
- Số hàng validation của cả 28 bảng canonical ở từng chunk giống baseline; legacy cube/metadata cũng cùng số hàng. Đây không phải phép so sánh toàn bộ giá trị từng hàng.
- Một lần chạy cho mỗi cấu hình, chưa đo lặp để tách nhiễu OS cache/JIT/IO. Kết quả chỉ đại diện mẫu này, không chứng minh tỷ lệ tăng tốc cho toàn bộ 601 chunk.
- Shuffle vẫn có hai partition, và tính CAMS sau collect vẫn tuần tự trên Python driver. Vì vậy tăng lên bốn luồng không cho tăng tốc bốn lần.
- DAG production vẫn dùng cấu hình hiện tại; phép đo này dùng `--threads 4` của benchmark runner.

## Bằng chứng

- `reports/legacy-timing/20261113-job28-local4/result.json`, `execution.log`, `report.md`, `stop.log`.
- `reports/legacy-timing/comparison-local1-local4-20261113.json`.
- `.local/cleanroom-legacy-timing-20261113-28-local4/plan.json`, receipt `timing-job-started.json` ghi threads=4.
- Dữ liệu, Bronze/Silver/Gold và snapshot được giữ. Service kiểm thử dừng sau khi nhả lease.
