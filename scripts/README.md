# Công cụ vận hành và kiểm chứng

Chạy các lệnh từ repository root. `backend/.venv/bin/python` là môi trường Python
của dự án; kiểm chứng real stack cần Docker, Spark, Nessie, MinIO và Trino.

| Nhóm | Công cụ được giữ |
| --- | --- |
| Chạy pipeline | `run_gold.py`, `run_medallion.py` |
| Kiểm tra dịch vụ | `health-check.ps1`, `test-spark.ps1`, `test-trino.ps1` |
| Inventory và khoa học dữ liệu nguồn | `inventory_landing.py`, `inventory_hourly_grib.py`, `audit_medallion_grib.py`, `review_gold_sources.py`, `verify_medallion_gold.py` |
| Gold hiện trạng và serving | `audit_gold.py`, `audit_gold_modernization.py`, `diagnose_gold_aqi_null.py`, `verify_gold_serving.py`, `verify_gold_readiness.py`, `verify_gold_dashboard_api.py` |
| Real-stack regression trong namespace test | `test_gold_pipeline.py`, `test_gold_history.py`, `test_gold_operations.py`, `test_gold_metric_withdrawal.py`, `test_gold_timeline_recovery.py` |
| Hiệu năng | `benchmark_gold_timeline.py`, `gold_performance_checks.py` |
| Pilot mô hình AQI V2 | `one_day_gold_live.py`, `one_day_gold_verify.py`, `verify_six_pollutant_aqi.py`, `check_six_pollutant_api.py` |
| Hàm kiểm chứng số học/hình học độc lập | `gold_numeric_oracle.py`, `one_day_gold_geometry.py` |
| Browser smoke | `check_gold_ui.mjs`, `check_gold_history_ui.mjs` |
| Kiểm chứng đường Parquet nghiên cứu | `verify_hourly_dashboard.py`, `check_hourly_dashboard.mjs` |

Các công cụ pilot V2 đọc namespace `gold_test_model_aqi_six_1day` và ngày nghiệm
thu đã ghi trong báo cáo. Chúng không phải lệnh backfill tự động. `check_gold_ui`
hỗ trợ `--live`; chế độ đọc response lưu sẵn chỉ là kiểm tra giao diện, không
được xem là nghiệm thu tích hợp.

Các bộ test được giữ vì có giá trị hồi quy:

```bash
backend/.venv/bin/python -m unittest discover -s scripts/tests -v
backend/.venv/bin/python -m unittest discover -s spark/jobs/silver/tests -v
PYTHONPATH=spark/jobs/gold backend/.venv/bin/python -m unittest discover -s spark/jobs/gold/tests -v
PYTHONPATH=airflow/dags backend/.venv/bin/python -m unittest discover -s airflow/tests -v
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests -q
npm --prefix frontend test
```

Nghiệm thu tích hợp có thể ghi dữ liệu vào namespace test. Đọc docstring, cấu
hình và [Gold runbook](../lakehouse/gold/RUNBOOK.md) trước khi chạy; bộ test đơn vị
ở trên không thay thế kiểm chứng Spark/Iceberg/Trino thật.

Đã bỏ các script so sánh với `git HEAD` của một đợt tối ưu, probe truy cập khi
pilot bị chặn, trình tạo lại báo cáo từ log cũ và ba script browser trùng vai trò,
gắn cứng với phiên sửa dashboard. Không xóa test hồi quy để làm suite dễ pass.
