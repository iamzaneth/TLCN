# Tài liệu Vietnam Air Quality Lakehouse

Bộ tài liệu mô tả hệ thống đang có và hướng dẫn chạy. Các lệnh Bash chạy từ
repository root, trừ nơi ghi rõ khác. Đối chiếu với code ngày 01/11/2026.

## Bắt đầu

| Công việc | Tài liệu |
| --- | --- |
| Hiểu kiến trúc, thành phần, chạy nhanh | [README dự án](../README.md) |
| Cấu hình `.env`, chạy hạ tầng và pipeline | [Vận hành](operations/RUN.md) |
| Cài FE/BE, mở dashboard, build và sửa lỗi kết nối | [Chạy dashboard](dashboard/run-dashboard.md) |
| Chạy Landing batch, Supabase daily hoặc Silver → Gold bằng Airflow | [Airflow](airflow/daily-supabase-pipeline.md) |
| Dựng lại riêng CAMS từ Silver | [CAMS rebuild](../lakehouse/gold/AIRFLOW_REBUILD.md) |
| Chạy các bộ kiểm tra | [Scripts](../scripts/README.md) |

## Mô tả hệ thống

| Thành phần | Tài liệu |
| --- | --- |
| Landing, Bronze, batch và manifest | [Landing → Bronze](lakehouse/landing-to-bronze.md) |
| Silver, chuẩn hóa, QC và lineage | [Silver](lakehouse/SILVER.md) |
| Gold, AQI, publication và timeline | [Gold](lakehouse/GOLD.md) |
| Dashboard, dữ liệu và API | [Dashboard](dashboard/README.md), [luồng xử lý](dashboard/data-processing.md) |
| Thu thập cloud và đồng bộ về local | [Supabase](supabase/README.md), [kiến trúc provider pipeline](architecture/supabase-daily-to-gold.md) |
| Phiên đăng nhập, cache profile và ranh giới phân quyền | [Auth session](web/AUTH_SESSION_RESTORE.md) |
| Khu vực Expert, API và quy ước phân tích | [Expert workspace](web/EXPERT_WORKSPACE.md) |
| Điều kiện đối chiếu QCVN, interval engine và API | [QCVN](dashboard/qcvn-exceedance-analysis.md) |
| Nguồn, grain, fields và đơn vị | [Từ điển dữ liệu](data/data-dictionary.md) |

## Tài liệu cạnh code

| Nội dung | Vị trí |
| --- | --- |
| Backend và cấu hình runtime | [backend/README.md](../backend/README.md) |
| Frontend và cấu trúc giao diện | [frontend/README.md](../frontend/README.md) |
| AQI mô hình trên giao diện | [frontend/MODEL_AQI.md](../frontend/MODEL_AQI.md) |
| Silver contracts và DDL | [Silver README](../lakehouse/silver/README.md), [silver.sql](../lakehouse/silver/silver.sql) |
| Silver jobs và công thức chuyển đổi | [Silver jobs](../spark/jobs/silver/README.md) |
| Gold physical schema | [SCHEMA.md](../lakehouse/gold/SCHEMA.md), [gold.sql](../lakehouse/gold/gold.sql) |
| Gold replay, rollback, withdrawal và serving | [RUNBOOK.md](../lakehouse/gold/RUNBOOK.md) |
| Spark config và dependencies | [Config](../spark/config/README.md), [JARs](../spark/jars/README.md) |

Code, DDL và source contracts là nơi tra tham số và schema chính xác.
`reports/` giữ fixture/checkpoint còn được công cụ sử dụng và output tạm được
Git ignore. Không lưu Markdown báo cáo theo từng đợt sửa; hướng dẫn có thể chạy
lại nằm trong `docs/`. Kết quả kiểm tra không thay thế trạng thái dịch vụ hiện tại.
