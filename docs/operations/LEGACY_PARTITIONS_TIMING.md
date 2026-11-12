# local[4]: hai và bốn shuffle partitions — 13/11/2026

Đã chạy thêm đúng **một Spark application**, mẫu CAMS 28 ngày / hai chunk 14 ngày, địa giới thật. Không chạy full history.

| Bước | 2 partitions | 4 partitions | Thay đổi thời gian |
| --- | ---: | ---: | ---: |
| Total Spark application | 217.38s | 217.41s | +0.01% |
| silver_cams | 30.70s | 31.63s | +3.05% |
| gold_chunk_1 | 72.94s | 72.34s | -0.82% |
| gold_chunk_2 | 75.26s | 75.42s | +0.21% |

Tổng thời gian thay đổi +0.01%. Với một lượt đo mỗi cấu hình, chênh lệch nhỏ này chưa cho thấy cải thiện rõ rệt; không kết luận cấu hình nào luôn nhanh hơn.

## Điều kiện phép đo

- Spark xác nhận `master=local[4]`, `default_parallelism=4`, `shuffle_partitions=4`, `driver_memory=2g`.
- Chỉ thay shuffle partitions 2 → 4. AQE vẫn bật như baseline; Spark có thể gộp partition nhỏ, nên không mặc định mọi stage đều có bốn task.
- Session benchmark đặt giá trị sau runtime default=2, trước mọi SQL đo. Không sửa default runtime hoặc DAG production; không thay thuật toán khoa học.
- Hash Landing/config giống baseline, bao gồm 20 field × 720 message/field, lưới 575 điểm và địa giới thật. Runtime lakehouse/aqi/Silver giống baseline.
- Mỗi trường hợp dùng catalog/S3 riêng và cùng image/máy. Có nhiễu cache/JIT/IO giữa các lượt; đây không phải benchmark nhiều lần.
- Các count validation ở 28 bảng canonical của từng chunk và count legacy cube/metadata khớp baseline; chưa so sánh đầy đủ giá trị từng hàng.

RAM container đỉnh lấy mẫu: 2 partitions 4.07 GiB; 4 partitions 3.88 GiB. Không phải peak heap chính xác.

## Các mốc tham chiếu

| Cấu hình | Tổng job |
| --- | ---: |
| local[1], 2 partitions | 298.89s |
| local[4], 2 partitions | 217.38s |
| local[4], 4 partitions | 217.41s |

Trong mẫu này, tăng số luồng từ 1 lên 4 cho cải thiện rõ hơn việc tiếp tục tăng shuffle partitions từ 2 lên 4. Chưa ngoại suy tỷ lệ này cho 601 chunk hoặc archive đầy đủ.

## Artifact

- `reports/legacy-timing/20261113-job28-local4-p4/result.json`, `execution.log`, `report.md`, `stop.log`.
- `reports/legacy-timing/comparison-local4-partitions2-4-20261113.json`.
- `.local/cleanroom-legacy-timing-20261113-28-local4-p4/plan.json` và `timing-job-started.json`.
- Service được dừng sau khi lease đã nhả; giữ toàn bộ dữ liệu, namespace, snapshot và báo cáo.
