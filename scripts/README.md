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
| `run_legacy_silver_checks.py` | Chạy từng test Spark/Iceberg cách ly mạng, lưu log và báo cáo Markdown; xem [báo cáo tiếp nhận](../docs/audit/LEGACY_SILVER_RESUMPTION.md) |
| `prepare_legacy_acceptance.py` | Đóng băng code/input và tạo Compose cách ly; không trigger DAG |
| `run_legacy_acceptance.py` | Chạy từng phase S3, lease, parity, DAG, API, audit; giữ báo cáo và state |
| `run_legacy_scheduler_recovery.py` | Kill worker và restart scheduler trong một Landing run cách ly, giữ bằng chứng retry |
| `audit_legacy_catalog.py` | Audit chỉ đọc catalog hiện hữu bằng code/config đã đóng băng |
| `measure_legacy_timing.py` | Đo một Spark application mẫu 14/28 ngày, lưu thời gian từng phase và RAM lấy mẫu; xem [ước lượng pipeline](../docs/operations/LEGACY_PIPELINE_TIMING.md) |
| `verify_legacy_api.py` | Đối chiếu HTTP Historical API với repository dùng Trino/publication thật |

Các script investigation/benchmark/report khác là công cụ phát triển, có thể
cần fixture hoặc báo cáo của chiến dịch trước; chúng không phải bước bootstrap.

`measure_legacy_timing.py --threads 4` chạy mẫu với `local[4]`; mặc định là 1.
Kết quả một lần so sánh: [LEGACY_LOCAL4_TIMING.md](../docs/operations/LEGACY_LOCAL4_TIMING.md).
Thêm `--shuffle-partitions 4` để đo 4 shuffle partitions; mặc định là 2.
Kết quả: [LEGACY_PARTITIONS_TIMING.md](../docs/operations/LEGACY_PARTITIONS_TIMING.md).

Quy trình Legacy Silver và benchmark người vận hành tự chạy:
[LEGACY_ACCEPTANCE.md](../docs/operations/LEGACY_ACCEPTANCE.md).
