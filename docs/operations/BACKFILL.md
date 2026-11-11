# Backfill CAMS

Hướng dẫn toàn bộ Landing: [Chạy từ đầu](../RUN_FROM_SCRATCH.md).
DAG `landing_batch_to_gold` mặc định tạo 601 chunk, tối đa 14 ngày/chunk,
từ 2003-01-01 đến trước 2026-01-02. Từng phép tính nguồn giới hạn 1–31 ngày.
Khoảng ngày theo Việt Nam, đầu inclusive/cuối exclusive; interpolation halo
không phải quan sát được publish thêm.

Để chạy một khoảng khác, trigger cùng DAG với ngày và chunk rõ ràng:

```json
{"sources":["cams"],"start_date":"2004-02-01","end_date":"2004-03-01","chunk_days":7}
```

Geography phải tồn tại trước CAMS. Các chunk dùng chung build identity và writer
lease; chỉ publish khi mọi required scope hoàn tất. Retry task lỗi trong cùng
DagRun, không xóa snapshot/stage để chạy tiếp. Source, policy và executable
phải ổn định trong cả build. Daily DAG dùng chung lease và có thể phải chờ.

Chỉ benchmark thực tế các khoảng nhỏ và tháng nhuận đã được hoàn tất. Chưa có
bằng chứng chạy trọn 23 năm. Dự trù 100–250 GiB trống là khoảng lập kế hoạch,
không phải đảm bảo giới hạn; theo dõi RAM, disk và thời gian khi mở rộng.
Bản đo giữ trong `reports/acceptance/historical-scaling.json`.
