# Scripts vận hành

Hướng dẫn chính: [Chạy từ đầu](../docs/RUN_FROM_SCRATCH.md).

| Script | Vai trò |
| --- | --- |
| `lakehouse-preflight.sh` | Kiểm tra hạ tầng/cấu hình |
| `verify_landing_sources.py` | Xác minh checkpoint nguồn Landing tĩnh |
| `lakehouse_reset_plan.py` | Liệt kê volume và writer, không reset |
| `lakehouse-bootstrap.sh` | Up/build, tạo schema và kiểm tra DAG |
| `lakehouse-status.sh` | Trạng thái Compose |
| `verify_clean_rebuild.py` | Đọc schema, pins và checksum Bronze |
| `serve_api.py` | Chạy backend |
| `run_live_database_tests.py` | Full Python tests với DB tạm riêng |

Các script investigation/benchmark/report khác là công cụ phát triển, có thể
cần fixture hoặc báo cáo của chiến dịch trước; chúng không phải bước bootstrap.
