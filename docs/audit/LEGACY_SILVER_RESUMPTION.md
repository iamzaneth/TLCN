# Legacy Silver — trạng thái tiếp tục bàn giao

> Báo cáo này ghi nhận trạng thái trước khi GRIB CAMS được tách theo năm.
> Mô tả Silver đọc toàn archive và tình trạng chưa chạy DAG không còn là hiện
> trạng; xem [bàn giao CAMS 13/11/2026](../CAMS_HANDOFF.md).

Cập nhật 13/11/2026 tại `/home/zaneth/Projects/TLCN`, trên nền HEAD
`36a3eac`. Đây là trạng thái hiện tại thay cho các nhận xét chưa hoàn thành
trong [biên bản ban đầu](../LEGACY_SILVER_HANDOFF.md). Biên bản phản ánh
workspace trước khi đóng gói commit.
Không xóa dữ liệu, snapshot, volume hoặc artifact của các lượt thử.

## Phần triển khai đã hoàn thành

- Landing giữ DAG cũ: **22 task**, năm nguồn trong Bronze/Silver, hai dataset
  reference, Gold CAMS chia chunk 14 ngày mặc định. Silver CAMS vẫn đọc toàn
  archive; khoảng ngày chỉ giới hạn Gold. Gold/API giữ contract hiện tại.
- Daily đã nối Silver provider cũ và có **14 task**. Bridge gọi chung bước
  verify/normalize, ghi hourly summaries cũ và giữ mọi revision/reporting
  inventory trong `silver.provider_revision`/`provider_scope`. Gold chỉ đọc
  snapshot revision đã ghim; không lấy winner từ summary hoặc đọc lại raw.
  Giữ supersession, quarantine, exact request-point identity, native units
  chưa xác minh, missing AQI và mapping chưa xác minh.
- Provider có migration nullable có kiểm tra kiểu cho các cột mapping/AQI
  Ninjas; schema extension sai bị chặn trước ghi. Không cast hoặc thay bảng.
  Sửa rejection riêng cho concentration/IAQI và không làm mất giá trị hợp lệ.
- Mỗi scope pin snapshot legacy, dataset/run/batch; head `ingestion_run` chung
  đổi do nguồn khác không làm mất pin. Pin provider được lưu cả trong input
  scope trước khi tạo build contract mới, rồi bind lại nếu nguồn unchanged.
  Đây là sửa lỗi phát hiện khi chạy daily replay thật.
- Build pin definition hash, kiểm tra trước recover/activation và mọi scope.
  Không resume build cũ bằng code khác. Retention bảo vệ pin canonical,
  legacy/provider trong mọi publication còn giữ, gồm staged/failed records.
- Mirror Bronze kiểm tra URI chuẩn, checksum, kích thước, inventory/sidecar,
  duplicate và dataset. Mirror hỏng/partial giữ nguyên, retry sang attempt mới.
- Đối chiếu thực phát hiện parser current bỏ qua `data_month`, xử lý khác
  blank sector và source-record locators. Đã sửa period tháng/năm, năm nhuận,
  blank keys, typed duplicate signatures và locator WAQI/emissions cho cùng
  logical records; không biến mất dữ liệu emission âm hoặc đoán đơn vị.
- Docker task kiểm tra đúng owner trước mỗi launch. PostgreSQL lease giữ lại
  khi còn task queued/retry/deferred hoặc writer/proxy chưa xác minh được.
  Volume `airflow-writer-lock` bổ sung owner marker và `flock` giữ suốt driver;
  driver cũ khởi động muộn bị từ chối trước Spark. Khi kernel lock BUSY,
  PostgreSQL vẫn giữ owner cũ. CLI chính thức cũng claim/revoke fence này.
- Image task dùng alias xác định từ image digest đã có, không pull; khắc phục
  DockerOperator không nhận image ID qua image-reference lookup.
- Có công cụ chuẩn bị plan đóng băng code/input, chạy từng phase, thử recovery
  scheduler/worker, so sánh HTTP API và audit catalog chỉ đọc. Xem
  [quy trình nghiệm thu](../operations/LEGACY_ACCEPTANCE.md).

## Bằng chứng đã có

| Kiểm tra | Kết quả | Phạm vi |
| --- | --- | --- |
| Lakehouse, Airflow, scripts, backend | **448 passed, 111 subtests passed** | 15 ca live-service skipped; một cảnh báo Starlette/httpx |
| Silver CAMS/Supabase | **34 passed, 52 subtests passed** | Scientific/unit contracts |
| Provider Spark/Iceberg | **PASS** | WAQI/Ninjas hai chiều tới Gold/dim/fact, correction, conflict/quarantine, failed raw/Silver rồi retry, unavailable, incomplete revision, pin đọc được khi head đổi/raw fixture không còn |
| CAMS metadata migration | **PASS** | Warehouse tạm: thiếu metadata bị chặn; re-ingest GRIB qua batch mới khôi phục 40 metric rows đúng batch |
| Snapshot expiry | **PASS** | Snapshot tạm hết hạn bị activation gate từ chối |
| MinIO mirror faults | **PASS** | Partial sidecar, corrupt mirror, fresh attempt, replay, source SHA sai |
| PostgreSQL/Docker/kernel lease | **PASS** | Hai contender một winner; bảy active task states; writer sống/proxy outage giữ khóa; kernel BUSY giữ owner cũ dù giả lập Docker inventory bỏ sót; stale driver bị chặn |
| Năm nguồn, S3 → legacy Silver → Gold | **PASS** | 26 bảng so sánh hai chiều với current, typed scientific columns và source-file references |
| Landing cùng DagRun sau lỗi image, rồi DagRun mới | **PASS** | DockerOperator thật; replay giữ scientific data pins |
| Daily qua legacy Silver | **PASS** | Hai provider, reference bootstrap, publication thật |
| HTTP API + Trino | **PASS** | Tám endpoint cùng publication; science check riêng về gió và model/regulatory eligibility |
| CAMS chunks/halo/correction | **PASS** | Hai ngày, chunk sau chạy trước; halo 11 giờ; hiệu chỉnh message lúc 23:00 Việt Nam; so sánh 26 bảng trước/sau correction với current tính lại; raw/native và canonical đều xác nhận delta 10 µg/m³, 19 field không đổi |
| Scheduler/worker recovery | **PASS** | Scheduler/LocalExecutor thật; kill WAQI Silver sau tiến độ → try 2; restart scheduler giữa CAMS Gold → try 2; DagRun success, lease được nhả |

CSV/reference/provider của acceptance là fixture tổng hợp. CAMS dùng message
thật được cắt từ đủ 20 GRIB; ca parity/DAG dùng 48 message mỗi field. So sánh
loại các operational lineage columns đã liệt kê trong log, giữ typed scientific
fields/source-record identity và kiểm tra reference tới Bronze. Đây chưa là
kiểm định toàn bộ lịch sử hoặc mọi nội dung lineage. Provider local có fixture
archive; daily thật kiểm tra S3 trong clean room, không gọi Supabase cloud.

Artifact nguồn, log và JSON/Markdown được giữ dưới `reports/` (gitignored):

- `legacy-silver-checks/20261112T134655Z-10e20415-provider/`
- `legacy-silver-checks/20261112T134304Z-0ee0e28e-geography/`
- `legacy-silver-checks/20261112T131543Z-c5b68b63-cams/`
- `legacy-silver-checks/20261112T131444Z-502f2a7d-snapshot/`
- `legacy-acceptance/aq-legacy-acceptance-5a080fcfeb/bronze-013396eb/`
- `legacy-acceptance/aq-legacy-acceptance-5a080fcfeb/lease-6a6411c4/`
- `legacy-acceptance/aq-legacy-acceptance-7d709d0a82/parity-e3bcc22a/`
- `legacy-acceptance/aq-legacy-acceptance-7d709d0a82/landing-18ed7a51/`
- `legacy-acceptance/aq-legacy-acceptance-7d709d0a82/landing-replay-7057ce62/`
- `legacy-acceptance/aq-legacy-acceptance-7d709d0a82/daily-9f0672f5/`
- `legacy-acceptance/aq-legacy-acceptance-7d709d0a82/verify-2c9e929b/`
- `legacy-acceptance/aq-legacy-acceptance-3b51a870eb/scheduler-recovery-f7549ba0/`
- `legacy-acceptance/aq-legacy-acceptance-3b51a870eb/lease-kernel-20261112T175104Z/`

`result.json` lưu run/build/image ID, task states và từng sự kiện.
Image Spark đã dùng:
`sha256:518c1fe5a06376fcf852ea345ba5330363187954a92df9b0f16b27606c3b09e3`.

Các lượt FAIL vẫn giữ nguyên: parity v2 phát hiện period/locator khác nhau;
Landing v3 lỗi lookup image; daily replay v3 phát hiện mất provider pin;
HTTP verify đầu tiên khác thứ tự GROUP BY ở endpoint không hứa thứ tự. Đã sửa
nguyên nhân; verifier chỉ sort hai endpoint không có thứ tự, không bỏ field.
Một lease test v1 chạy chồng ca Spark bị gate chặn đúng; lượt chạy tuần tự đạt.
Không xóa bằng chứng lỗi để thay bằng PASS.

## Catalog hiện hữu và migration

Đã audit chỉ đọc catalog giữ lại của project `aq-cleanroom-cleanroom-rebuild`:
`reports/legacy-catalog-audit/aq-cleanroom-cleanroom-rebuild-592c1021/`.
Không có 28 bảng legacy Silver; đây là catalog canonical hiện tại, chưa phải
schema legacy cần ALTER. Có 28 canonical tables được tham chiếu và 150 snapshot;
không có reference snapshot bị mất. Publication hiện hữu:
`45f817b707d29b9390b63a02439c461e8c9496e4af8309438e9f0c7fa463a0b9`.

Audit ghi `ready_for_ingest=false` vì thiếu bảng legacy. Trình tự migration là
bootstrap bổ sung bảng dưới writer lease, kiểm tra schema/locations, dùng build
mới re-ingest Bronze/GRIB đã xác minh và chỉ publish sau validation. Không sửa
publication/pin cũ. Lượt audit không bootstrap, không ghi probe, không expire.
Các volume catalog production gốc không có tại workspace này; không giả định
catalog clean room là production hoặc khẳng định quyền ghi trên production.

Đối với cube lịch sử thiếu metadata: không suy diễn metadata từ array hoặc
nối run khác; re-ingest source retained bằng batch mới. Rehearsal nhỏ đã đạt.
Geography identity/component/provider mapping thay đổi vẫn fail closed đến khi
complete dependent rebuild được kiểm chứng. Đây là giới hạn triển khai có chủ
ý, không phải migration tổng quát cho mọi thay đổi địa giới lịch sử.

## Nghiệm thu trên bản sửa mới nhất

Plan v7: `.local/cleanroom-legacy-20261112-v7/plan.json`, project
`aq-legacy-acceptance-3b51a870eb`. Toàn bộ ma trận chính đã **PASS**:

| Phase | Artifact | Kết quả |
| --- | --- | --- |
| bootstrap | `bootstrap-fce6eb35` | PASS, 78.2 giây |
| daily | `daily-005da064` | PASS, 255.9 giây |
| daily-replay | `daily-replay-b86a4e67` | PASS, 191.9 giây |
| daily-failure | `daily-failure-93087dac` | PASS, 211.6 giây |
| daily-retry | `daily-retry-7e268129` | PASS, 185.7 giây |
| landing-replay | `landing-replay-fe0639c9` | PASS, 313.7 giây |
| parity | `parity-4a540507` | PASS, 136.7 giây |
| bronze | `bronze-786062db` | PASS, 13.9 giây |
| verify | `verify-034f0d1d` | PASS, 7.0 giây |
| audit | `audit-d1a38b36` | PASS, 10.7 giây |

Scheduler recovery và kernel lease cũng PASS, xem artifact ở trên.
Failure/retry dùng cùng logical date `2026-11-12T17:52:18.233140+00:00`:
failure giữ nguyên pointer, retry hoàn tất publication và nhả lease.
Landing replay sau daily giữ nguyên scientific data pins.

Publication cuối được HTTP/science verification xác nhận:
`f8dfe17ef42d898d34519443cd6cdf3b529e7cb86a144b8b13abb6eddfb13585`.
Audit cuối không thiếu bảng/schema/metadata CAMS hoặc snapshot tham chiếu.
Project v7 đã dừng sau khi xác nhận không còn lease/DagRun hoạt động;
volume, object, failed attempts và mọi artifact vẫn được giữ.

Ca bổ sung CAMS hai chunk/correction chạy trong plan mới
`.local/cleanroom-legacy-20261113-v10/plan.json` (project
`aq-legacy-acceptance-286acac07c`). Runtime lakehouse/Silver/DAG giống hệt v7;
plan mới thêm regression test đã đóng băng. Các phase đều **PASS**:

| Phase | Artifact | Kết quả |
| --- | --- | --- |
| Bootstrap | `bootstrap-d2644a29` | PASS |
| CAMS chunks/halo/correction | `cams-correction-719cedd4` | PASS; xem `science.json` và `execution.log` |
| Audit sau correction | `audit-c6f2e92d` | PASS |

Hai lượt original/corrected đều không có hàng thiếu/thừa ở 26 bảng so sánh.
Chuẩn hóa đơn vị được kiểm tra riêng, không dùng phép equality giữa hai luồng
để thay thế assertion về mức tăng vật lý. Source GRIB chỉ sửa trong bản sao
tạm; bytes gốc và bytes corrected đã archive đều giữ trong Bronze riêng.
Không có thay đổi thuật toán Gold trong lượt bổ sung này.

Đã hoàn thành phần triển khai và nghiệm thu giới hạn của bàn giao; không còn
hạng mục code/test nhỏ đang dang dở trong ma trận trên. V7/v9/v10 đều đã dừng
service sau khi kiểm tra không còn writer/lease/DagRun hoạt động; dữ liệu,
publication, snapshot và bằng chứng lỗi được giữ. `runtime-final.json` ghi
kiểm tra cuối của v10. Benchmark/full history và triển khai catalog đích là
các bước vận hành riêng dưới đây, chưa được xác nhận đã thực hiện.

Lượt v9 `cams-correction-4af9b324` giữ lại kết quả FAIL của assertion kiểm thử:
đối chiếu Gold trước/sau correction đã qua, nhưng phép kiểm tra độc lập nhân
`1e9` lần nữa trên canonical cube đã là `ug/m3`. Đã sửa test: kiểm tra raw
GRIB với hệ số `1e9`, rồi kiểm tra canonical unit và delta trực tiếp 10 µg/m³.
Không thay thuật toán tính hoặc giá trị Gold. Audit v9 sau lỗi vẫn PASS
(`audit-f9e35460`); project dừng sau khi xác minh lease được nhả.

## Phần dành cho người vận hành

Đã bổ sung hai job đo thời gian 14/28 ngày theo yêu cầu tiếp theo, xem
[ước lượng pipeline](../operations/LEGACY_PIPELINE_TIMING.md). Đây là mẫu CAMS
đã cắt riêng, không chạy full history hoặc 601 chunk. Ma trận benchmark lớn
7/14/31 ngày theo quy trình đầy đủ và full history chưa chạy. Công cụ/lệnh và cách ghi số
đo đã có trong hướng dẫn nghiệm thu; người vận hành tự chạy theo bàn giao gốc.
Chưa có bằng chứng RAM/JVM/container hoặc performance cho 23 năm. Không tự
trigger production; không dùng kết quả nhỏ để xác nhận production readiness.
Việc triển khai/migration trên catalog đích phải dùng build mới, kiểm tra
writer, ownership, schema, definition hash và retained pins trước khi ghi.
