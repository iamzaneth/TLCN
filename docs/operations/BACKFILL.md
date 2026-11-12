# Backfill CAMS

Hướng dẫn toàn bộ Landing: [Chạy từ đầu](../RUN_FROM_SCRATCH.md).
DAG `landing_batch_to_gold` dùng một task Bronze CAMS để lưu các GRIB gốc, một task Silver CAMS để xử lý phạm vi đã chọn, sau đó mặc định tạo 601 chunk Gold tối đa 14 ngày/chunk từ 2003-01-01 đến trước 2026-01-02. Từng phép tính Gold giới hạn 1–31 ngày. Luồng mới cần kiểm thử tích hợp và đo hiệu năng trước khi chạy toàn bộ lịch sử.
Khoảng ngày theo Việt Nam, đầu inclusive/cuối exclusive; interpolation halo
không phải quan sát được publish thêm.

Các nguồn Landing được lập kế hoạch qua Bronze trước, sau đó qua Silver; Gold và dim/fact chỉ chạy khi mọi scope Silver đã hoàn tất. Mỗi nguồn dùng một task trong mỗi giai đoạn.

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
