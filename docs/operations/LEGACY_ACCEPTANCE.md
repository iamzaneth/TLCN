# Nghiệm thu Legacy Silver trong clean room

Không dùng lệnh trong tài liệu này để trigger production. Bộ chuẩn bị tạo
project/volume/network mới, đóng băng code/DAG/backend và tạo dữ liệu thử nhỏ;
không mount Landing production vào các task xử lý. Không có lệnh teardown,
reset, xóa Bronze hay snapshot. Các artifact và container lỗi được giữ lại.

## Chuẩn bị và chạy từng phase

```bash
python3 scripts/prepare_legacy_acceptance.py --output .local/cleanroom-legacy-my-check
```

Lệnh trên chỉ chuẩn bị code, cấu hình và fixture. Nó lấy 48 message đầu mỗi
trường trong 20 GRIB thật, tạo CSV/reference/provider giả và không khởi động
DAG. `compose.json` chứa credential riêng của clean room, quyền `0600`, nằm
trong thư mục được gitignore. `plan.json` không chứa credential; lưu hash code,
input, project và phạm vi Gold. Các cloud credential của Compose gốc bị bỏ.

```bash
LEGACY_PLAN=.local/cleanroom-legacy-my-check/plan.json
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase bootstrap
python3 scripts/run_legacy_scheduler_recovery.py --plan "$LEGACY_PLAN"
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase bronze
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase lease
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase parity
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase cams-correction
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase landing
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase landing-replay
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase daily
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase daily-replay
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase daily-failure
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase daily-retry
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase verify
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase audit
```

Chạy **tuần tự**, chỉ chuyển bước sau khi đọc `report.md` của bước trước.
`reports/legacy-acceptance/<project>/<phase>-<id>/` giữ log, JSON kết quả và
báo cáo Markdown. Script từ chối code/input bị thay đổi so với plan, volume
ngoài project, nguồn xử lý chưa đóng băng hoặc writer/DagRun đang hoạt động.
Không chạy kiểm thử Spark khác đồng thời với ca lease: phép kiểm tra Docker
cố ý bảo thủ trên toàn daemon. Không coi việc tạo plan hoặc PASS một phase là
PASS toàn bộ ma trận.

- `bronze`: copy/sidecar MinIO thật; partial sidecar, mirror hỏng và retry sang
  attempt mới. Mọi object thử được giữ lại.
- `lease`: hai contender trên PostgreSQL thật, task queued/deferred/retry,
  writer Docker thật được đánh dấu, proxy outage được inject. Giữ DagRun thử
  và container marker đã dừng. Nếu fail và còn lease, điều tra owner/writer;
  không tự xóa Variable để đi tiếp.
- `parity`: năm nguồn qua S3/legacy Silver và Gold, so sánh hai chiều với luồng
  hiện tại trong namespace riêng. So sánh typed scientific columns; báo cáo
  liệt kê operational lineage columns được loại khỏi phép equality, đồng thời
  kiểm tra source-file references trỏ vào Bronze đã xác minh. Không thay thế
  kiểm tra toàn bộ nội dung lineage.
- `landing`/`daily`: chạy DAG thật bằng `DAG.test` trong clean room,
  qua DockerOperator và pool/lease thật, không chỉ render command.
- `cams-correction`: hai chunk ngày liên tiếp (chunk sau chạy trước), halo 11 giờ, sửa đúng một
  message PM2.5 lúc 23:00 giờ Việt Nam của ngày đầu trong bản sao GRIB tạm;
  Gold legacy cập nhật được đối chiếu
  với namespace current tính lại toàn bộ hai ngày từ source đã sửa. Kiểm tra
  độc lập mức tăng 10 µg/m³ và 19 field nguồn không đổi. Cần plan mới có script
  regression này; không thêm file vào jobs của plan cũ.
- `daily-failure`: lỗi trước pointer phải trả mã lỗi và giữ nguyên publication;
  `daily-retry` phải hoàn tất publication bằng lượt mới.
- `verify`: HTTP qua FastAPI TestClient dùng backend đã đóng băng và Trino thật;
  đối chiếu JSON với repository đọc cùng publication. Kiểm tra độc lập gió và
  không phát hành regulatory verdict từ dữ liệu model không đủ điều kiện.
- `audit`: chỉ đọc schema, locations, metadata CAMS và các snapshot còn được
  publication tham chiếu. Không tự migration hoặc expire.

Để diễn tập cùng DagRun với code đã đóng băng, truyền cùng ISO clock vào hai
lượt `--logical-date`, ví dụ failure rồi retry. Bằng chứng ghi logical date và
task states/try numbers. `airflow dags test` tái chạy task trong rehearsal;
đây khác với kiểm thử scheduler restart hoặc worker bị mất thật.

`run_legacy_scheduler_recovery.py` dùng scheduler/LocalExecutor thật. Chạy ngay
sau bootstrap, trước lần ingest Silver đầu tiên: script dừng scheduler mặc
định của đúng project, chạy scheduler thử có retry delay một giây, kill đúng
container WAQI Silver sau log tiến độ, rồi restart scheduler giữa CAMS Gold.
Nó chờ writer cũ dừng trước khi cho scheduler tiếp tục, kiểm tra task retry,
publication và lease, rồi phục hồi scheduler mặc định nếu đạt. Khi lỗi, giữ
run/lease/container để điều tra; không clear task hoặc xóa khóa tự động.
Không chạy script này trên project production hoặc plan đã có writer.

Task Docker kiểm tra quyền sở hữu lease trước mỗi lần khởi động. Volume
`airflow-writer-lock` chứa owner marker và khóa `flock` được driver giữ suốt
tiến trình; driver cũ khởi động muộn bị từ chối trước khi tạo Spark session.
Lease PostgreSQL chỉ được đổi/nhả sau khi khóa kernel đồng ý. Cả CLI chính
thức và task Airflow dùng cơ chế này; lệnh Spark tùy ý ngoài entry point được
kiểm soát không được coi là writer đã được điều phối.

```bash
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase daily-failure --logical-date 2026-11-12T15:00:00+00:00
python3 scripts/run_legacy_acceptance.py --plan "$LEGACY_PLAN" --phase daily-retry --logical-date 2026-11-12T15:00:00+00:00
```

Nếu cần đổi code, tạo clean room/plan mới; giữ plan và dữ liệu cũ. Không chỉnh
code đóng băng hay resume bằng definition hash khác. Các ca dài của ma trận
này do người vận hành chạy và gửi lại báo cáo theo bàn giao ban đầu.

## Migration và schema hiện hữu

`legacy_schema_audit.py` là công cụ đọc catalog, không bootstrap hay sửa bảng.
`scripts/audit_legacy_catalog.py --help` hướng dẫn audit một catalog đã chạy
bằng code/config đã đóng băng; công cụ không tự khởi động service hoặc ghi probe.
Chạy `--phase audit` trên clean room để xem định dạng báo cáo trước khi vận
hành audit tương tự trên catalog hiện hữu. Báo cáo thiếu table/column/type,
vị trí lưu, cube thiếu đủ 20 message metadata và snapshot bị mất. Công cụ
không chứng minh quyền ghi/ownership bằng write probe.

Provider bridge thêm `silver.provider_revision` và `silver.provider_scope`.
Các bảng hourly cũ vẫn được ghi bằng transform cũ; revision extension giữ đủ
revision và reporting inventory cho chính sách Gold hiện tại. Gold đọc pin
revision extension, không chọn winner từ summary và không đọc lại raw JSON.

Ninjas cần nullable `admin_unit_version_id`/`admin_code` khi mapping chưa xác
minh, và nullable `overall_aqi` khi nguồn thiếu giá trị. Bridge kiểm tra kiểu
hiện hữu rồi dùng `ALTER COLUMN ... DROP NOT NULL` cho đúng các cột này;
không xóa/cast/ghi đè dữ liệu. Bảng extension sai schema bị chặn trước ingest.
Các entry point Supabase cũ vẫn giữ mặc định validation cũ; nhánh bridge truyền
tùy chọn giữ giá trị đã chuẩn hóa, AQI thiếu và mapping theo contract Gold.

Metadata CAMS lịch sử không được suy diễn từ array trong cube. Đã có rehearsal
nhỏ: xóa metadata trong warehouse tạm → adapter từ chối → ingest lại GRIB đã
xác minh bằng batch mới → cube/metadata/run/batch khớp. Với lịch sử thật, cần
build mới và re-ingest từ Bronze/GRIB còn giữ, dưới lease; đây là job dài.
Không sửa run thành succeeded hoặc nối metadata của run khác vào cube cũ.

Thay đổi geography identity/component/provider mapping vẫn fail closed. Chưa
có migration tổng quát cho mọi thay đổi địa giới trên lịch sử đã publish; phải
chứng minh complete dependent rebuild trước khi mở rộng hỗ trợ.

Retention inventory bảo vệ cả pin `aq_silver`/`aq_gold` và pin Silver cũ/provider
trong mọi publication được giữ, gồm staged/failed records. Không expire chúng
bằng lịch dọn snapshot độc lập với inventory này.

## Benchmark lớn — người vận hành tự chạy

Đã có lượt đo theo yêu cầu riêng: hai Spark application mẫu 14/28 ngày với
static/địa giới thật. Kết quả, công thức ngoại suy và giới hạn nằm tại
[LEGACY_PIPELINE_TIMING.md](LEGACY_PIPELINE_TIMING.md). Lượt này không chạy
full history và không thay thế ma trận benchmark lớn bên dưới.

Sau khi ma trận nhỏ đạt, chuẩn bị từng quy mô ở clean room mới:

```bash
python3 scripts/prepare_legacy_acceptance.py --output .local/cleanroom-legacy-bench-7 --benchmark-days 7
python3 scripts/prepare_legacy_acceptance.py --output .local/cleanroom-legacy-bench-14 --benchmark-days 14
python3 scripts/prepare_legacy_acceptance.py --output .local/cleanroom-legacy-bench-31 --benchmark-days 31
```

Mỗi plan giới hạn Gold đúng 7/14/31 ngày, chunk tối đa 14 ngày; Silver đọc toàn
bộ archive **đã cắt riêng của fixture**, không đọc archive production. Số
message không được giả định bằng số giờ; coverage thực tế phải được kiểm tra
trong Gold. Không suy ra performance 23 năm từ fixture này.

Chạy `bootstrap`, `landing`, `landing-replay`, `verify`, `audit` như trên với
plan tương ứng. Chỉ chạy một quy mô tại một thời điểm. Báo cáo giữ wall time,
log `AQ_REBUILT`/`driver_max_rss_kib` và pin trước/sau. Python peak RSS không
phải peak JVM/container RAM; nếu đo Docker stats bên ngoài, ghi rõ chu kỳ lấy
mẫu và coi peak đó là sampled peak. Không ghi nhãn an toàn RAM/production khi
chưa có số đo và kết quả đầy đủ. Không có benchmark full-history tự động.
