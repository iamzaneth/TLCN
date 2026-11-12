# Chạy Landing qua Silver cũ và Gold hiện tại

DAG `landing_batch_to_gold` có hai nhóm `landing_to_bronze` và
`bronze_to_silver`, mỗi nhóm gồm CAMS, Climate TRACE, WAQI và hai bộ dữ liệu
hành chính trong `reference`. Silver cũ ghi vào `nessie.silver`; các bộ chuyển
đổi tạo đầu vào cho phép tính Gold hiện tại. Gold chỉ được kích hoạt sau khi
các scope và snapshot đã được kiểm tra.

Cấu hình Spark mặc định của cả Landing và daily DAG là `local[4]`,
`spark.sql.shuffle.partitions=2`, driver heap 2 GiB và AQE bật. Các Spark task
vẫn được điều phối qua writer lease/pool, mỗi lần một writer.

**Trigger DAG** với cấu hình trống dùng `DEFAULT_FULL_RUN_CONF` trong file DAG:
Gold từ ngày Việt Nam 2003-01-01 đến trước 2026-01-02, chia 14 ngày mỗi chunk.
Để giới hạn phạm vi Gold, có thể dùng cấu hình JSON:

```json
{
  "gold": {
    "start_date": "2025-01-01",
    "end_date": "2025-01-02",
    "chunk_days": 14
  }
}
```

Ngày bắt đầu được tính vào phạm vi; ngày kết thúc không được tính. Chunk Gold
phải từ 1 đến 31 ngày. `publish_gold: false` dừng sau Silver, không chạy Gold
hoặc chuyển con trỏ publication. DAG này luôn xử lý cả năm nguồn Landing;
provider trực tuyến có DAG riêng.

**Khoảng ngày chỉ giới hạn Gold.** Giống DAG cũ, Silver CAMS đọc và xử lý toàn
bộ 20 file GRIB gốc, kể cả khi chỉ chọn một ngày Gold. Vì vậy chọn một ngày
không làm Silver nhanh tương ứng. Silver cũ dùng cube rộng và đã có thử nghiệm
gần giới hạn heap 2 GiB; chưa có bằng chứng chạy thành công toàn bộ lịch sử.
Nên kiểm tra dung lượng và theo dõi RAM khi người vận hành chạy thử. Không suy
ra thời gian 23 năm từ kết quả kiểm thử ngắn.

Mỗi lần chạy tạo Bronze bất biến kèm sidecar và giữ snapshot Silver theo build.
Các file mirror thử hoặc chưa hoàn tất không tự xóa; retry sử dụng lại bản hợp
lệ hoặc tạo prefix attempt mới. Không xóa Bronze, snapshot, acceptance namespace
hoặc dữ liệu hiện có để chạy lại. Các task cùng dùng writer lease và pool;
nếu một lượt dừng, lượt sau chỉ thu hồi khóa cũ sau khi Airflow xác nhận lượt
trước đã kết thúc, không còn task hoạt động và Docker không còn writer Spark.
Nếu không xác nhận được, khóa được giữ lại.

Các ca nghiệm thu DAG Landing/daily, provider Silver, replay/recovery và
Gold/API trong môi trường cách ly đã đạt; xem
[báo cáo nghiệm thu](../audit/LEGACY_SILVER_RESUMPTION.md).
Chưa chạy toàn bộ lịch sử hoặc xác nhận production readiness.
