# Bàn giao CAMS và DAG

## Cập nhật cấu trúc nguồn 13/11/2026

Landing hiện có 20 thư mục biến, mỗi thư mục chứa `2003.grib` đến `2025.grib` (460 tệp). Luồng `run.py` chọn năm theo phạm vi UTC và 11 giờ đệm, Bronze lưu nguyên tệp năm đã chọn, Silver legacy xử lý mỗi năm thành một batch 20 biến và chỉ ghi timestamp thuộc phạm vi; Gold vẫn tính theo chunk ngày. Các ghi chú bên dưới mô tả lịch sử trước khi tách tệp và không còn là mô tả đường dẫn/hiệu năng hiện hành.

Cập nhật lúc 13:48 ngày 12/11/2026, giờ Việt Nam. Workspace: `/run/media/trinhnguyen/New Volume/TLCN/TLCN`. Nhánh hiện tại `update-dag`, HEAD `04359ba` (`sửa luồng dag`), trùng `origin/update-dag`; `main` ở `cec7b4c`. Không reset các thay đổi của người dùng; đọc `git status` và diff trước khi sửa. Không xóa volume, Bronze, dữ liệu Silver/Gold, snapshot, acceptance namespace hoặc state.

## Mục tiêu và cách làm việc

Người dùng muốn pipeline Landing đi qua Bronze → Silver → Gold/dim/fact; CAMS có một task Bronze, một task Silver cho khoảng đã chọn và Gold chia mặc định 14 ngày. Muốn chọn tháng/năm/khoảng ngày trước khi trigger và đặc biệt muốn chọn phạm vi ngắn **thực sự tiết kiệm thời gian**. Schema Silver hiện tại và Gold/API cần giữ đúng. Khi có benchmark hoặc job dài, chuẩn bị lệnh để **người dùng tự chạy**, lưu báo cáo `.md` và chờ họ gửi kết quả; không tự theo dõi liên tục gây tốn token.

## Code hiện tại

- Commit `04359ba` chứa DAG phân tầng và code cần thiết: `airflow/dags/landing_batch_to_gold.py`, `lakehouse_workflows.py`, `spark/jobs/lakehouse/run.py`, `cams.py`, `static_staging.py`, tests và tài liệu `docs/design/cams-staged-backfill.md`. Tất cả Bronze chờ hoàn tất trước Silver; tất cả Silver trước Gold. Chưa kiểm thử tích hợp thành công toàn bộ DAG, Gold/API, retry và recovery.
- Các thay đổi **chưa commit** hiện chỉ gồm `airflow/dags/lakehouse_workflows.py`, `landing_batch_to_gold.py`, `airflow/tests/test_recovered_workflows.py`, `docs/operations/BACKFILL.md`: thêm form Airflow chọn `period_type` = `date_range`, `month`, `year`, và `year`, `month`, `start_date`, `end_date`; quy đổi phạm vi [đầu, cuối) theo ngày Việt Nam. `date_range` để trống cả hai ngày dùng toàn bộ mặc định; `month` cần năm/tháng và hai ô ngày trống; `year` cần năm và tháng/ngày trống. Ngày nhập dạng văn bản YYYY-MM-DD. Mặc định nếu không chỉ định `sources` thì chạy tất cả nguồn; nếu không chỉ định `publish_gold` thì sẽ publish. `publish_gold:false` chỉ ngăn chuyển con trỏ, không ngăn ghi staging/snapshot. Ví dụ và hướng dẫn ở `docs/operations/BACKFILL.md`.
- Đã chạy `PYTHONPATH=spark/jobs/lakehouse backend/.venv/bin/python -m pytest -q airflow/tests/test_recovered_workflows.py spark/jobs/lakehouse/tests/test_static_staging.py`: 33 passed. `docker compose exec -T airflow-scheduler airflow dags list-import-errors` từng trả `No data found`. Điều đó không chứng minh chạy Spark/Gold thành công.
- Người dùng yêu cầu chỉ giữ thay đổi DAG và code phụ thuộc; do đó đã bỏ các tối ưu batch, đường append và giới hạn MERGE tại `core.py`, cùng code cube rộng và công cụ chẩn đoán. `schema.sql` và `core.py` hiện theo HEAD. Silver CAMS hiện là mỗi dòng `(grid_id, valid_time_utc, metric)`, batch theo `len(cube)>=2400`, Spark MERGE theo code hiện tại. Đường MERGE có lịch sử OOM với heap 2 GiB; chưa chứng minh xử lý an toàn toàn bộ lịch sử. Sao lưu tạm các file đã dọn có thể còn ở `/tmp/cams-before-dag-cleanup.tar.gz`, không đảm bảo tồn tại sau reboot; không tự khôi phục toàn bộ.

## Vì sao một ngày năm 2025 vẫn chậm

`cams.stage_bronze` lưu 20 file GRIB gốc đầy đủ. Trong `cams.ingest` nhánh `bronze_slices`, Silver sao chép cả 20 file về local và checksum từng file. Sau đó đọc tuần tự từ đầu; vòng `while` gọi `read_message`/align và chỉ sau đó mới bỏ qua khi `t<lo`. `read_message` lấy nhiều metadata và giá trị, nên chọn 2025 vẫn có thể xử lý qua dữ liệu từ khoảng 2003 trước khi đến khoảng cần chạy. `run.py` còn checksum inventory nguồn. Khoảng Silver gồm halo 11 giờ và cận trên theo code; Gold chỉ publish phạm vi yêu cầu. Log hiện tại không chỉ rõ đã đến bước copy, hash hay quét, nên không suy đoán chính xác tiến độ/ETA.

Hướng cần nghiên cứu: truy xuất GRIB theo phạm vi bằng chỉ mục byte offset/message hoặc phân vùng Bronze thời gian, giữ checksum, validation 20 fields, metadata, tính toàn vẹn nguồn, lineage, halo, grid alignment, thứ tự thời gian, retry và snapshot. Không cache metadata một cách mù quáng: profile cho thấy metadata có thể thay đổi và được dùng trong hợp đồng. Đo tách copy/checksum, tìm offset, decode, Silver, Gold; so sánh dữ liệu khoa học và lineage hai chiều trên phạm vi biên, tháng/năm nhuận, ngày đầu/cuối, cập nhật và lỗi. Giữ bảng production, chạy acceptance namespace riêng, không tự ý can thiệp DAG đang chạy.

## Kết quả thử nghiệm đã có

Với 20 Bronze thật, 2.490 thời điểm, batch 240 trên code tạm trước khi dọn: benchmark schema hiện tại insert/replay/update khoảng 187,9/189,6/200,1 giây. Profile GRIB `read_message` khoảng 86 giây; `codes_get` của `name`, `shortName`, `paramId`, `units` cộng khoảng 48 giây; tạo message khoảng 16 giây; `get_array(values)` khoảng 1,3 giây. Thời gian được đo có overhead và không tách hoàn toàn IO/decode.

Cube rộng thử nghiệm cho kết quả đầy đủ hai chiều missing=0, extra=0 nhưng chậm hơn: 202,8/221,5/246,7 giây, heap mẫu tới khoảng 1,99/2 GiB. Anti-join thử nghiệm: 196,0/224,3/274,1 giây, đối chiếu và các trường hợp thử đạt, vẫn không tốt hơn; đã đưa schema và Gold về bản mỗi metric một dòng. Mỗi phương án một lượt, cache và JVM có giới hạn so sánh; không kết luận chung cho mọi thiết kế. Các báo cáo bị gitignore có thể còn tại `reports/cams-diagnostics/`, đặc biệt `cams-20261112-105626-598915.md` (chuẩn), `cams-20261112-113344-901045.md` (profile metadata), `cams-20261112-114634-161754.md` (cube rộng), `cams-20261112-122106-179879.md` (anti-join). Những benchmark đó chạy trước khi code tối ưu tạm được bỏ, không đại diện trực tiếp cho code hiện tại. Không extrapolate ETA 23 năm.

## Runtime lúc kiểm tra 13:48 ngày 12/11

Lượt `manual__2026-11-12T12:55:36+07:00` hiện **failed**. Config thực tế là `date_range`, `2025-01-01` đến trước `2025-01-02`, không có `sources` hay `publish_gold`: nếu thành công sẽ chạy tất cả nguồn và publish. Bronze 4/4 thành công; task Silver CAMS map index 3 bắt đầu 13:26:03 và bị đánh dấu failed khoảng 13:46. Log `airflow/logs/dag_id=landing_batch_to_gold/run_id=manual__2026-11-12T12:55:36+07:00/task_id=sources_silver/map_index=3/attempt=1.log` ghi `State ... externally set to failed` và SIGTERM; không có bằng chứng từ log này rằng OOM là nguyên nhân. Các Silver khác từng thấy success nhưng lúc kiểm tra sau cùng cũng báo failed; không suy diễn nguyên nhân thay đổi trạng thái. Gold/publish `upstream_failed`, chưa chạy. `release_build_lease` success; `aq_active_build` không còn. `docker ps` lúc kiểm tra không thấy container Spark task độc lập; chỉ master/worker. Runtime có thể thay đổi, hãy kiểm tra lại trước khi hành động.

Lượt trước `manual__2026-11-12T12:55:15+07:00` từng fail, task release skipped nên để lại `aq_active_build`; đã giải phóng có điều kiện sau kiểm tra owner, trạng thái DAG và container. Người dùng muốn dừng DAG rồi chạy DAG mới mà không phải dọn khóa thủ công. `acquire_build_lease` đã tồn tại trước thay đổi, dùng Variable và pool `iceberg_writer`. Không tự xóa khóa chỉ vì DAG failed: phải xác minh writer/container đã dừng và xóa có điều kiện dưới lock pool. Cần thiết kế cleanup khi stop/skip/failure để không nhả khóa trong khi Spark còn ghi; không tự giả định `all_done` luôn chạy trong mọi trường hợp bị skip/đổi state từ ngoài.

## Việc nên làm tiếp

1. Theo yêu cầu người dùng, ưu tiên làm cho chạy phạm vi ngắn thực sự nhanh; trước hết đo và thiết kế đọc GRIB có chọn thời gian, không chỉ chỉnh form. Không tiếp tục tối ưu batch/cube rộng khi chưa có bằng chứng mới.
2. Kiểm tra môi trường và definition hash trước mọi rerun; không clear/resume build cũ qua code khác, không mở đồng thời writer. Người dùng từng tự đánh dấu DAG failed, không tự trigger/chạy full history.
3. Kiểm thử tích hợp tách biệt cho luồng DAG, snapshot, retry/recovery, Gold/dim/fact/API, halo và lineage; sau đó mới cân nhắc backfill lớn. Không khẳng định hệ thống đã production-ready.
