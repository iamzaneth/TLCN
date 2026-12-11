# AQ Lakehouse

Phân tích chất lượng không khí Việt Nam theo pipeline:
**Landing → Bronze → Silver → Gold → Publication → API → Dashboard**.

Tài liệu dự án trong `docs/`:

- [Schema lakehouse](docs/LAKEHOUSE_SCHEMA.md): Bronze, Silver nguồn, Silver chuẩn hóa, Gold và publication.
- [Mô tả dữ liệu](docs/DATA.md): nguồn, biến, đơn vị, thời gian và chất lượng.
- [Luồng xử lý](docs/PIPELINE.md): hai DAG, publication và đường đọc dữ liệu.
- [Chạy từ đầu](docs/RUN_FROM_SCRATCH.md): cấu hình, bootstrap và xử lý Landing/API.
- [Chạy dashboard](docs/RUN_DASHBOARD.md): API, frontend, Auth/Live và kiểm tra kết nối.
- [Migration bố cục Gold](scripts/README.md#migration-bố-cục-gold): kiểm tra và cập nhật Lakehouse đang chạy sau khi kéo nhánh mới.
- [Kết quả tối ưu hiệu năng](docs/PERFORMANCE_OPTIMIZATION.md): benchmark, lần triển khai Gold và dữ liệu phục vụ rollback.

Giữ nguồn Landing và các checkpoint/checksum vận hành còn lại trong `data/checkpoints/` khi reset Docker. Raw API
WAQI/Ninjas không được giữ trong Landing; dữ liệu API nạp qua Supabase sau đó.

Chatbot dùng chung ba role: [Cấu hình, quyền và giới hạn](docs/CHATBOT.md).
