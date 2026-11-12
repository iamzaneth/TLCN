# Backfill CAMS

Hướng dẫn toàn bộ Landing: [Chạy từ đầu](../RUN_FROM_SCRATCH.md).
DAG `landing_batch_to_gold` dùng một task Bronze CAMS để lưu các GRIB gốc, một task Silver CAMS để xử lý phạm vi đã chọn, sau đó mặc định tạo 601 chunk Gold tối đa 14 ngày/chunk từ 2003-01-01 đến trước 2026-01-02. Từng phép tính Gold giới hạn 1–31 ngày. Luồng mới cần kiểm thử tích hợp và đo hiệu năng trước khi chạy toàn bộ lịch sử.
Khoảng ngày theo Việt Nam, đầu inclusive/cuối exclusive; interpolation halo
không phải quan sát được publish thêm.

Các nguồn Landing được lập kế hoạch qua Bronze trước, sau đó qua Silver; Gold và dim/fact chỉ chạy khi mọi scope Silver đã hoàn tất. Mỗi nguồn dùng một task trong mỗi giai đoạn.

Trong Airflow, mở DAG `landing_batch_to_gold`, chọn **Trigger DAG**, sau đó
chọn `month`, `year` hoặc `date_range` tại mục khoảng thời gian CAMS:

- `month`: nhập năm và tháng; để trống hai ô ngày. Ví dụ tháng 2/2025.
- `year`: nhập năm; để trống tháng và hai ô ngày. Ví dụ năm 2025.
- `date_range`: nhập cả ngày bắt đầu và ngày kết thúc; để trống năm/tháng.
  Ngày kết thúc không được tính vào khoảng chạy. Để trống cả hai ô sẽ dùng
  phạm vi mặc định toàn bộ lịch sử, không phải tháng hiện tại.

Khi trigger bằng JSON/API, ví dụ tháng 2/2025:

```json
{"sources":["cams"],"period_type":"month","year":2025,"month":2}
```

Hoặc cả năm 2025:

```json
{"sources":["cams"],"period_type":"year","year":2025}
```

Khoảng ngày rõ ràng vẫn được hỗ trợ:

```json
{"sources":["cams"],"start_date":"2004-02-01","end_date":"2004-03-01","chunk_days":7}
```

Phạm vi này giới hạn CAMS Silver và các chunk Gold; CAMS Bronze vẫn lưu và
kiểm tra các file GRIB gốc đầy đủ. Các nguồn static được xử lý theo snapshot,
không được lọc theo tháng/năm CAMS. Nếu không chỉ định `sources`, các nguồn
static mặc định cũng chạy.

Geography phải tồn tại trước CAMS. Các chunk dùng chung build identity và writer
lease; chỉ publish khi mọi required scope hoàn tất. Retry task lỗi trong cùng
DagRun, không xóa snapshot/stage để chạy tiếp. Source, policy và executable
phải ổn định trong cả build. Daily DAG dùng chung lease và có thể phải chờ.

Chỉ benchmark thực tế các khoảng nhỏ và tháng nhuận đã được hoàn tất. Chưa có
bằng chứng chạy trọn 23 năm. Dự trù 100–250 GiB trống là khoảng lập kế hoạch,
không phải đảm bảo giới hạn; theo dõi RAM, disk và thời gian khi mở rộng.
Bản đo giữ trong `reports/acceptance/historical-scaling.json`.
