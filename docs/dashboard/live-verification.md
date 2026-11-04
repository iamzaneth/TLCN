# Kiểm thử và kiểm chứng Live/Historical

Đây là hướng dẫn chạy lại, không phải nhật ký kết quả của từng lượt chạy.
Các lệnh chạy từ repository root. Kết quả pass/fail được in ra terminal.

## Kiểm tra thông thường

```bash
npm --prefix frontend test
npm --prefix frontend run lint
npm --prefix frontend run build
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests -q
npm --prefix frontend run test:e2e
```

- `frontend/tests/`: quy tắc AQI, tỉnh/quần đảo, thời gian, model dashboard và transport.
- `frontend/e2e/`: hồi quy trình duyệt với fixture dùng chung trong `e2e/fixtures/`.
  Playwright tự khởi động Vite ở cổng 5178, dùng Chrome và transport giả lập riêng.
  Có kiểm tra SSE/revision reconciliation, ETag, cập nhật hai nguồn độc lập,
  hover/focus/touch, tái sử dụng DOM, zoom/pan, đổi mode và bảy kích thước màn hình.
- `backend/tests/`: API, manifest/SHA-256, geography, cache và Gold. Helper dùng
  chung ở `live_fixtures.py`/`gold_fixtures.py`; không import từ file test khác. Test GRIB hoặc
  PostgreSQL cô lập có thể skip khi thiếu dữ liệu/cấu hình. Đọc lý do skip.

Fixture trình duyệt không chứng minh kết nối Supabase thật. Không giảm bộ test
hồi quy chỉ để bớt file output.

## Artifact có giới hạn

Mặc định Playwright dùng reporter terminal, chỉ giữ screenshot/trace của test
thất bại. Hai suite dùng `frontend/test-results/e2e/` và
`frontend/test-results/operational/`; mỗi suite thay output cũ khi chạy lại.
Không tự ghi hàng chục ảnh thành công hay báo cáo JSON vào source/docs.

Khi cần xem ảnh cho một lần review giao diện:

```bash
TLCN_CAPTURE_ARTIFACTS=1 npm --prefix frontend run test:e2e
```

Ảnh và báo cáo đính kèm nằm trong output của test tương ứng, không tạo thư mục
mới theo timestamp. Sau khi xem và xử lý lỗi:

```bash
npm --prefix frontend run test:clean
```

Lệnh dọn chỉ xóa output Playwright; không chạm database, cache runtime, backup,
receipt hay dữ liệu nguồn. Không chạy trong lúc Playwright đang hoạt động.

## Kiểm chứng dịch vụ thật, chỉ đọc

Khởi động FE/BE theo [run guide](run-dashboard.md), trỏ frontend tới API đang
kết nối Supabase và Gold thật, rồi chạy:

```bash
TLCN_OPERATIONAL_URL=http://127.0.0.1:5186 npm --prefix frontend run test:operational
python3 scripts/audit_live_geography.py --api http://127.0.0.1:8002
```

Đổi URL cho đúng môi trường. Suite operational mặc định không ghi DB: kiểm tra
User/Admin, khôi phục kết nối, hover, mobile, ETag và Gold/calendar thật. AQI và
độ phủ được đọc tại thời điểm chạy, không lấy kết quả audit cũ làm dữ liệu mới.
Audit geography ghi đè báo cáo gần nhất tại `reports/live/geography.json`.

Case Supabase commit/WAL chỉ chạy khi chủ động bật
`TLCN_RUN_CLOUD_ISOLATED_TEST=1`, sau khi chuẩn bị schema test và server cô lập
bằng `scripts/live_cloud_integration.py`. Dùng `--help` và xem
[Live serving](live-monitoring.md). Không chạy case ghi vào project/schema khác
chỉ để tạo lại báo cáo. Giữ context của schema test cho đến khi cleanup hoàn tất.

## PostgreSQL cô lập

```bash
docker run --rm -d --name tlcn-live-test-pg \
  -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_DB=tlcn_live_test \
  -p 127.0.0.1:55439:5432 postgres:16.6-alpine -c wal_level=logical
LIVE_TEST_DATABASE_URL='postgresql://postgres@127.0.0.1:55439/tlcn_live_test?sslmode=disable' \
  PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_live_database.py -q
docker stop tlcn-live-test-pg
```

Tests từ chối host không phải loopback và tên DB không có prefix `tlcn_live_test`.
Chúng dựng lại public schema trong DB tạm; không dùng DB đang phục vụ ứng dụng.

Không lưu Markdown nhật ký/nghiệm thu theo từng lần chạy; xem
[quy ước output](../../reports/README.md). Backup/receipt riêng tư trong
`.local/` không phải artifact test có thể xóa tùy tiện.
