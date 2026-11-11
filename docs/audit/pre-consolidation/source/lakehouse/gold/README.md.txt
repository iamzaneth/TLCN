# Gold Lakehouse

Gold lưu kết quả phân tích đã materialize bằng Iceberg trên MinIO. Spark tạo
facts/marts từ Silver thành công; Trino và FastAPI đọc release/timeline đã công
bố. Namespace mặc định: Spark `nessie.gold`, Trino `iceberg.gold`.

| Nội dung | Tài liệu |
| --- | --- |
| Kiến trúc, nguồn, AQI và publication | [Mô tả Gold](../../docs/lakehouse/GOLD.md) |
| Physical fields và partitions | [SCHEMA.md](SCHEMA.md), [gold.sql](gold.sql) |
| Chạy pipeline thủ công và backfill theo chunk | [RUN.md](../../docs/operations/RUN.md#silver--gold) |
| Replay, correction, rollback, withdrawal, serving | [RUNBOOK.md](RUNBOOK.md) |
| Dựng lại CAMS bằng Airflow | [AIRFLOW_REBUILD.md](AIRFLOW_REBUILD.md) |
| Cấu hình và chạy dashboard | [Dashboard](../../docs/dashboard/run-dashboard.md) |

Contract CLI/Airflow mặc định là
[cams-eac4-hourly-model-v2.json](contracts/cams-eac4-hourly-model-v2.json), nguồn
`EAC4-hourly-v1`, sáu chất và 14 chỉ số môi trường. AQI mô hình v2 có facts riêng
với VN_AQI tham chiếu. Provider AQI và emissions giữ nhánh/semantics riêng.

Release pin source/output snapshots; lịch sử dùng timeline nguyên tử. Missing
và AQI không đủ điều kiện giữ NULL/reason. Không đổi source metadata để cấp
eligibility tham chiếu, không trộn snapshot heads với immutable releases.
