# Sửa lỗi timeout lịch sử dashboard

> Hồ sơ theo thời điểm nghiệm thu. Log/ảnh và kết quả trung gian đã được dọn; các kết quả dưới đây không phải một lần kiểm tra mới. Xem [chính sách lưu bằng chứng](../../README.md).

Ngày kiểm tra: 2026-10-31. Chỉ thay read path/UI; không sửa công thức AQI, pipeline hoặc Gold publication.

## Nguyên nhân đã tái hiện

Frontend giới hạn request `monthly` ở 30 giây. Backend đọc sáu pollutant tuần tự,
phân trang qua cùng timeline riêng cho từng chất. Request 2003–2025 thực hiện 140
Trino statements (3.727 snapshot references tính cả lần đọc dimension), mất 83,765 giây.
Mỗi query cũng trả nhiều cột mart không cần cho dashboard. Đây là bottleneck của
serving projection, không phải bằng chứng dữ liệu lịch sử bị mất.

Một lỗi khác: monthly filter dùng `metadata.start/end` của khoảng đang xem làm
biên thời gian nguồn, nên có thể chặn việc chọn năm cũ dù `availableYears` có năm đó.

## Thay đổi

- Gom cả sáu concentration pollutants vào một lần đọc trên mỗi nhóm snapshot.
- Chỉ project các cột dashboard thực sự sử dụng.
- Tối đa ba nhóm truy vấn độc lập chạy song song; cùng một timeline context và
  immutable snapshot map. Giữ giới hạn 16 scans cho hourly/daily, 32 cho monthly,
  giới hạn từng page 25.000 rows và tổng rendering 150.000 pollutant rows.
- Pagination theo row không đọc lặp nhóm snapshot kế tiếp; monthly không cắt một
  tháng thành các mean riêng rồi lấy trung bình lại.
- Monthly concentration giữ `sum(concentration_sum)/sum(valid_hours)` từ daily
  sufficient statistics. NULL, lịch chưa publish, withdrawal và semantic checks giữ nguyên.
- Monthly request budget là 120 giây, giống daily, để phù hợp request nhiều năm khi
  cold start. Đây là phần bảo vệ bổ sung; tối ưu backend đã đưa case tái hiện xuống dưới 30 giây.
- Monthly picker dùng `observationStart/observationEnd` của nguồn cho historical bounds.
- Cập nhật fixture timeline trong test semantic rejection để có đúng pinned context;
  không bỏ assertion phát hiện mixed semantics.

## Kết quả với Gold thật

| Khoảng đo | Trước | Sau | Số điểm tỉnh/tháng |
|---|---:|---:|---:|
| Monthly 2003-01-01–2025-12-31 | 83,765 s | 6,856 s | 9.384 ở cả hai |

Sau tối ưu: 25 statements, 622 snapshot references tính cả dimension. Kết quả Trino
trung gian giảm từ khoảng 36,9 MB xuống 24,3 MB (đo bằng JSON serialized của script,
không phải số network bytes hay kích thước response cuối của FastAPI).
Đây là đo local, có ảnh hưởng cache của Trino/MinIO; không phải cam kết latency production.

Trước (`history-before.txt`, bản tạm đã dọn) · Sau (`history-after.txt`, bản tạm đã dọn)

Đối chiếu với projection cũ trong git HEAD, trên cùng timeline:

| Độ phân giải | Phạm vi | Điểm | Giá trị trước/sau |
|---|---|---:|---|
| Monthly | Năm 2020 | 408 | Khớp |
| Daily | Tháng 01/2020 | 1.054 | Khớp |
| Hourly | 01–02/01/2020 UTC | 1.632 | Khớp |

So sánh toàn bộ trend fields, sample counts, nullable values, release IDs và missing scopes.
Số thực dùng tolerance 1e-12. [Bằng chứng](history-values.json).

Browser thực hiện thao tác thật `Tháng → Chọn khoảng thời gian → Chọn nhanh → Toàn bộ thời gian → Áp dụng`:

- User: HTTP 200, khoảng 9,443 giây, 9.418 điểm.
- Admin: HTTP 200, khoảng 10,931 giây, 9.418 điểm.
- Khoảng picker gồm tháng 01/2026 nên nhiều hơn phép đo kết thúc 12/2025 một tháng × 34 tỉnh.
- Không có alert hoặc JavaScript page errors.

[Browser results](history-browser.json) · User screenshot (`history-user-real.png`, bản tạm đã dọn) · Admin screenshot (`history-admin-real.png`, bản tạm đã dọn)

## Kiểm thử

- Backend: 58 passed, 3 skipped; exit 0. Log (`history-backend-tests.txt`, bản tạm đã dọn).
- Frontend: 5 test entry files passed; exit 0. Log (`history-frontend-tests.txt`, bản tạm đã dọn).
- ESLint, TypeScript/Vite build, git diff --check: exit 0.
- Các test mới kiểm tra gom pollutant, giới hạn snapshot scans, monthly sufficient
  statistics, row cursor không nhân bản page và chọn năm cũ ngoài query window hiện tại.

## Vận hành

Backend đang chạy không có `--reload` phải được khởi động lại để nạp read path mới.
Frontend dev tự reload; production frontend cần build/triển khai bản mới.
Server phục vụ browser validation dùng API 8022 và Vite 5182, không thay thế hoặc dừng
server của người dùng đang chạy trên cổng khác.

Reproduce từ repository root:

```bash
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests -q
npm --prefix frontend test
npm --prefix frontend run lint
npm --prefix frontend run build
node scripts/check_gold_history_ui.mjs /path/to/playwright/index.mjs
```

Browser checker dùng `GOLD_UI_BASE_URL` (mặc định Vite 5178). Công cụ so sánh
với `git HEAD` và browser script gắn cứng với phiên sửa lỗi đã được dọn. Kết quả
so sánh gốc vẫn nằm trong `history-values.json`; các test hồi quy được giữ nguyên.
