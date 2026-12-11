# Scripts vận hành

Hướng dẫn: [Chạy từ đầu](../docs/RUN_FROM_SCRATCH.md) và [Chạy dashboard](../docs/RUN_DASHBOARD.md).

| Script | Vai trò |
| --- | --- |
| `lakehouse-preflight.sh` | Kiểm tra cấu hình và điều kiện chạy stack |
| `lakehouse-bootstrap.sh` | Build/up và khởi tạo Lakehouse |
| `lakehouse-status.sh` | Xem trạng thái Compose |
| `lakehouse_ops.py` | Logic dùng chung cho bootstrap và vận hành |
| `migrate_gold_layout.py` | Kiểm tra và áp dụng migration phân vùng cho ba bảng Gold |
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

## Migration bố cục Gold

Sau khi kéo các thay đổi về nhánh cần triển khai, chạy từ thư mục gốc của checkout đang được Spark mount. Nhánh cần có cả script này và thay đổi liên quan trong `spark/jobs/lakehouse/`. Lakehouse Compose phải đang chạy và có phiên công bố Gold hợp lệ.

```sh
python3 scripts/migrate_gold_layout.py --check
python3 scripts/migrate_gold_layout.py --apply
```

`--check` chỉ đọc phiên công bố, snapshot và bố cục file hiện tại. `--apply` dùng khóa ghi và quy trình kiểm chứng sẵn có, rồi kiểm tra số dòng, phiên công bố mới và các snapshot ngoài phạm vi. Nếu đã hoàn tất, cả hai lệnh báo `ready` và thoát. Script kiểm tra mã nguồn đang được Spark mount, tác vụ ghi đang chạy và dung lượng MinIO trước khi rewrite. Các dịch vụ đang chạy không cần khởi động lại cho migration này.

Script áp dụng phân vùng `months(period_start_utc), granularity` cho `fact_pollutant_measurement`, `fact_environmental_measurement` và `fact_pollutant_iaqi`. Phiên công bố trước vẫn dùng được để rollback. Khi dùng Compose riêng, truyền `--compose PATH` và `--project NAME` cho cả hai lệnh.

```sh
python3 scripts/lakehouse_ops.py process -- --restore PRIOR_PUBLICATION_ID
```

Thay `PRIOR_PUBLICATION_ID` bằng ID được in khi kiểm tra trước migration. Với Compose riêng, truyền cùng `--compose PATH --project NAME` trước dấu `--`. [Kết quả lần triển khai và bằng chứng kiểm chứng](../docs/PERFORMANCE_OPTIMIZATION.md).
