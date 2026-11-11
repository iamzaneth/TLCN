# AQ Lakehouse

Phân tích chất lượng không khí Việt Nam theo pipeline:
**Landing → Bronze → Silver → Gold → Publication → API → Dashboard**.

**[Hướng dẫn chạy từ đầu](docs/RUN_FROM_SCRATCH.md)** bao gồm cấu hình, reset
Docker, bootstrap, chạy toàn bộ Landing bằng DAG và khởi động API/dashboard.

- [Kiến trúc](docs/architecture/OVERVIEW.md)
- [Schema Gold](docs/architecture/GOLD_SCHEMA.md)
- [Lineage và nguồn](docs/architecture/DATA_LINEAGE.md)
- [Publication và phục hồi](docs/architecture/PUBLICATION.md)
- [Hợp đồng dữ liệu](docs/README.md)

Giữ các nguồn Landing và checkpoint trong `reports` khi reset Docker. Raw API
WAQI/Ninjas không được giữ trong Landing; dữ liệu API nạp qua Supabase sau đó.
