# Scripts vận hành

Hướng dẫn: [Chạy từ đầu](../docs/RUN_FROM_SCRATCH.md) và [Chạy dashboard](../docs/RUN_DASHBOARD.md).

| Script | Vai trò |
| --- | --- |
| `lakehouse-preflight.sh` | Kiểm tra cấu hình và điều kiện chạy stack |
| `lakehouse-bootstrap.sh` | Build/up và khởi tạo Lakehouse |
| `lakehouse-status.sh` | Xem trạng thái Compose |
| `lakehouse_ops.py` | Logic dùng chung cho bootstrap và vận hành |
| `verify_landing_sources.py` | Xác minh checkpoint, nguồn Landing và checksum |
| `lakehouse_reset_plan.py` | Kiểm tra điều kiện reset; không tự xóa volume |
| `verify_clean_rebuild.py` | Xác minh schema và publication đang phục vụ |
| `serve_api.py` | Khởi động backend |
| `init-minio.sh` | Khởi tạo object storage cho Compose |
| `stage_providers.py` | Chuẩn bị dữ liệu provider cho pipeline |
| `repair_live_supabase.py` | Công cụ sửa cấu hình Live khi cần |
| `preserve_bronze.py` | Bảo toàn dữ liệu Bronze phục vụ khôi phục |
| `health-check.ps1` | Kiểm tra sức khỏe dịch vụ |

Các file JSON/Parquet/checksum còn lại dưới `data/checkpoints/` là đầu vào của cơ chế xác minh và khôi phục nguồn. Giữ nguyên chúng khi vận hành hoặc reset stack.

Checkpoint được chuyển từ `reports/acceptance/` sang `data/checkpoints/`; khi chuyển dữ liệu từ checkout cũ, cập nhật đường dẫn evidence trong coverage proof và SHA256 của proof trong checkpoint. Thư mục dữ liệu này vẫn được giữ ngoài Git.
