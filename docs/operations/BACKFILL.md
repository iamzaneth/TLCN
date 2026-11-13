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

**Khoảng ngày cũng giới hạn nguồn CAMS cho Bronze và Silver.** Landing hiện là
`CAMS/EAC4/{biến}/{năm}.grib`; job chỉ chọn các tệp năm cần cho khoảng UTC,
gồm năm kề trước khi phần đệm 11 giờ vượt qua ranh giới năm. Silver legacy xử
lý từng nhóm 20 tệp của một năm và chỉ ghi timestamp trong phạm vi cần thiết.
Chọn một ngày vẫn cần đọc/kiểm tra tệp của cả năm đó; không tương đương với
đọc một ngày GRIB. Gold tiếp tục chia chunk 14 ngày mặc định.

Lần chạy 2024-01-01 đến trước 2026-01-01 ngày 13/11/2026 đã publish thành
công: CAMS Silver khoảng 21 phút 38 giây, 53 Gold chunk cộng khoảng 4 giờ 50
phút thời lượng task thành công. Gold chậm dần khi bảng fact tích lũy, và một
chunk đã cần 4 GiB driver heap để phục hồi sau lỗi OOM ở 2 GiB. Cấu hình DAG
mặc định vẫn là 2 GiB; không suy ra full history sẽ hoàn tất hoặc có ETA ổn
định. Xem [bàn giao CAMS](../CAMS_HANDOFF.md) trước khi chạy phạm vi lớn.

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
