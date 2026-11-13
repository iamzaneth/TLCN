# Tách giai đoạn backfill CAMS

Mục tiêu: giữ schema, dim/fact và cơ chế công bố hiện tại, nhưng xử lý CAMS theo thứ tự Bronze → Silver → Gold thay vì thực hiện đủ ba tầng trong từng khoảng ngày. Mã giai đoạn đã được triển khai; DagRun 2024–2025 ngày 13/11/2026 đã publish thành công sau khi phục hồi một Gold chunk OOM. Kết quả này chưa kiểm chứng toàn lịch sử.

- Lập kế hoạch một build với danh sách khoảng thời gian và danh tính nguồn/chính sách/mã cố định.
- Bronze: chọn các tệp `CAMS/EAC4/{biến}/{năm}.grib` giao với phạm vi UTC cần xử lý, gồm 11 giờ đệm trước ngày bắt đầu; lưu nguyên vẹn từng tệp năm vào Bronze và ghi inventory/checksum.
- Silver: đọc và kiểm chứng từng nhóm 20 biến của một năm, chỉ ghi các timestamp trong phạm vi đã chọn vào `cams_grid` và `cams_cube`, giữ đúng khóa và provenance theo tệp năm. Xử lý theo lô giới hạn bộ nhớ trong một task; hoàn tất trước giai đoạn Gold.
- Gold: xử lý từng khoảng từ Silver, tính theo tỉnh, cập nhật dim/fact và thống kê kỳ. Giữ halo, semantics, chính sách và khóa như hiện tại.
- Duy trì writer lease cho toàn build, checkpoint từng giai đoạn và từng khoảng Gold; retry không bỏ sót, ghi đè sai hoặc công bố build chưa hoàn chỉnh. Chỉ activate khi mọi scope hoàn tất và kiểm tra quan hệ thành công.
- Kiểm thử so sánh toàn bộ hàng khoa học với luồng hiện tại trên khoảng ngắn, tháng nhuận và ranh giới chunk; kiểm thử gián đoạn/retry và publish. Benchmark thời gian, RAM và dung lượng trước khi mở rộng.

Trên DAG `landing_batch_to_gold`, `run.py` thực thi các phase `bronze`, `silver`, `gold` trong các task riêng. `cams.ingest` vẫn hỗ trợ đường combined cho các lệnh khác. Gold dùng cube Silver đã pin và chỉ activate sau khi toàn bộ build được xác minh. Build kiểm tra checksum mã thực thi; không chỉnh mã đang được mount vào DagRun đang chạy.

Quan sát runtime 2024–2025: tính CAMS mỗi chunk gần như ổn định, nhưng đối chiếu/ghi fact Gold chậm dần theo lượng dữ liệu đã tích lũy. `dimensional.materialize` hiện giới hạn theo series, chưa theo ngày chunk; `incremental.reconcile` so sánh toàn scope series và `run.py:validate` kiểm tra toàn bảng sau mỗi chunk. Đây là vấn đề hiệu năng còn mở, cần giữ semantics correction/deletion khi tối ưu; xem [bàn giao CAMS](../CAMS_HANDOFF.md).
