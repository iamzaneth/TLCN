# Output tạm và checkpoint

Không lưu Markdown báo cáo nghiệm thu hoặc nhật ký sửa lỗi. Tài liệu có thể tái
sử dụng nằm trong [docs](../docs/README.md); lệnh kiểm tra tại
[scripts](../scripts/README.md).

Các input/checkpoint được giữ để tiếp tục hoặc đối chiếu cùng batch:

- `medallion_migration/grib/inventory.json` và `variable-registry.json`: inventory
  nguồn đã ghi nhận; không thay thế việc kiểm kê dữ liệu hiện tại.
- `medallion_migration/runner*/dataset-checkpoints.json`: trạng thái Bronze batch
  dùng khi resume. Không xóa như artifact thông thường.

Output mới mặc định bị Git ignore. Audit ghi đè file kết quả gần nhất thay vì
thêm bản sao theo ngày. Playwright chỉ giữ ảnh/trace khi lỗi trong
`frontend/test-results/`; capture thành công là tùy chọn. Dọn sau khi xem bằng
`npm --prefix frontend run test:clean`.

Không xóa dữ liệu nguồn, Iceberg snapshots, publication, private backup, receipt
hoặc context schema test để dọn report. Không chạy lại pipeline để tái tạo báo
cáo cũ. Lệnh vận hành hiện hành nằm trong
[Gold runbook](../lakehouse/gold/RUNBOOK.md) và
[hướng dẫn kiểm thử](../docs/dashboard/live-verification.md).
