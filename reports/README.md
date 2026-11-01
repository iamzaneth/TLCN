# Bằng chứng nghiệm thu

Chỉ giữ báo cáo kết luận, kết quả số liệu cần đối chiếu và bằng chứng cuối cùng
của các lần nghiệm thu quan trọng. Các tài liệu ở đây ghi lại một thời điểm;
không thay thế việc kiểm tra dữ liệu hoặc publication đang chạy.

| Nội dung | Bắt đầu từ |
| --- | --- |
| DAG Silver → Gold, mặc định reset và nghiệm thu Airflow thật | [Airflow readiness](gold/airflow_readiness/VALIDATION.md) |
| AQI mô hình sáu chất V2 | [Six-pollutant AQI](gold/aqi_historical_optimization/SIX_POLLUTANT_AQI.md) |
| Kiểm chứng đầy đủ 20 biến và hình học của pilot ban đầu | [One-day pilot](gold/aqi_historical_optimization/ONE_DAY_GOLD_PILOT.md) |
| Thiết kế và giới hạn historical serving | [Gold modernization](gold/aqi_historical_optimization/VALIDATION.md) |
| Benchmark có phạm vi đo rõ ràng | [Performance](gold/performance/README.md) |
| Nghiệm thu Medallion theo nguồn | [Migration](medallion_migration/VALIDATION.md) |

Sau đợt dọn dẹp ngày 31/10/2026:

- Xóa log lặp, ảnh chụp, export API trung gian, báo cáo bị chặn đã hết hiệu lực,
  bản sao inventory và công cụ lưu trữ của model AQI V1.
- Giữ kết quả số học độc lập, snapshot/release IDs, bản ghi truy vấn Trino của
  pilot, log build/replay cuối cùng và log DAG nghiệm thu cuối cùng.
- Giữ `runner*/dataset-checkpoints.json`: runner dùng chúng để tiếp tục cùng
  Bronze batch khi chạy lại. Đây là trạng thái vận hành, không phải file rác.
- Giữ nguyên các bộ test hồi quy và công cụ kiểm chứng có thể chạy lại; xem
  [scripts](../scripts/README.md).
- Không xóa log Airflow đang hoạt động, dữ liệu nguồn, Iceberg snapshots,
  publication hoặc môi trường cài đặt.

Kết quả mới vẫn có thể ghi vào `reports/` nhưng mặc định bị Git ignore. Chỉ thêm
ngoại lệ trong `.gitignore` cho bằng chứng cuối cùng đã được xem xét. Không commit
toàn bộ log, screenshot hoặc inventory của mỗi lần chạy. Các liên kết tới file
trung gian đã xóa được đổi thành văn bản và ghi rõ trong báo cáo cũ.

Không chạy lại pipeline chỉ để tái tạo báo cáo đã dọn. Các script kiểm chứng và
lệnh kiểm thử hiện hành nằm trong [scripts/README.md](../scripts/README.md) và
[Gold runbook](../lakehouse/gold/RUNBOOK.md).
