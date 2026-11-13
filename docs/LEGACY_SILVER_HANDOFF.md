# Bàn giao: khôi phục Silver cũ, giữ Gold hiện tại

> Đã tiếp nhận tại HEAD `36a3eac` ngày 12/11/2026. Xem
> [báo cáo tiếp tục thực hiện](audit/LEGACY_SILVER_RESUMPTION.md) cho thay đổi,
> kiểm thử và các phần còn thiếu mới nhất. Nội dung bên dưới giữ nguyên như
> biên bản lúc bàn giao; trạng thái chưa commit/runtime không còn là hiện trạng.
> Với cấu trúc GRIB tách theo năm và DagRun 2024–2025 đã publish, xem
> [bàn giao CAMS hiện hành](CAMS_HANDOFF.md).

Cập nhật 14:59 ngày 12/11/2026, giờ Việt Nam. Workspace:
`/run/media/trinhnguyen/New Volume/TLCN/TLCN`; nhánh `update-dag`, HEAD
`b279ecf` (`commit để test silver cũ gold hiện tại`). Mọi thay đổi mô tả bên
dưới **chưa commit**; có nhiều thư mục/file untracked. Người dùng yêu cầu dừng
triển khai và ghi bàn giao cho người khác. Không reset, clean, xóa hoặc ghi đè
các thay đổi này. Xem `git status --short`, `git diff` và cả file untracked
trước khi tiếp tục. Tài liệu trước đó là `docs/CAMS_HANDOFF.md`; thông tin về
code chưa commit trong tài liệu cũ đã lỗi thời so với file này.

## Yêu cầu đã xác nhận

- Khôi phục **toàn bộ thiết kế Silver cũ** cho các nguồn, giữ thiết kế Gold/API
  hiện tại, sửa các phép tính/adapter cần thiết.
- Đưa DAG Landing về cấu trúc DAG cũ người dùng đã gửi: từng nguồn trong hai
  nhóm Bronze và Silver, `reference` có hai dataset, Gold CAMS chia chunk 14
  ngày mặc định. Người dùng chọn **trở về DAG cũ**, không giữ biểu mẫu chọn
  ngày/tháng/năm. DAG cũ cho phép cấu hình JSON và Silver CAMS đọc toàn bộ
  archive; khoảng ngày chỉ giới hạn Gold.
- Người dùng mong có DAG hoàn chỉnh để tự chạy; **chưa được khẳng định đã hoàn
  tất hay sẵn sàng production**. Đặc biệt provider trực tuyến và kiểm thử toàn
  DAG vẫn chưa xong, xem bên dưới.
- Không xóa volume, Bronze, dữ liệu Silver/Gold, snapshot, acceptance namespace
  hay state. Không tự chạy full history hoặc trigger DAG thật. Nếu benchmark hay
  job dài, chuẩn bị lệnh để người dùng tự chạy, lưu báo cáo `.md`, chờ kết quả;
  không tự theo dõi liên tục. Kiểm tra DAG/writer và definition hash trước khi
  rerun; không clear/resume build cũ bằng code khác hoặc mở đồng thời writer.

## Kết luận hiện tại

Đã khôi phục code Silver/Bronze cũ và viết/nối nhánh thử nghiệm cho **DAG
Landing**. DAG đã được thay đổi và Airflow có thể nạp nó, nhưng chưa có bằng
chứng chạy thành công một DagRun đầy đủ từ Bronze đến publication trên môi
trường cách ly. Chưa kiểm thử full history, retry/recovery thực tế toàn DAG,
Gold/API thực tế hoặc tải lớn. **Không hướng dẫn người dùng trigger production
cho đến khi kiểm thử còn thiếu và các rủi ro dưới đây được xử lý.**

DAG `supabase_daily_to_gold` và `spark/jobs/lakehouse/provider.py` vẫn dùng luồng
provider hiện tại, chưa nối Silver provider cũ. Điều này là phần còn thiếu so
với yêu cầu “toàn bộ Silver cũ”. Không khẳng định provider đã được chuyển đổi.

## Trạng thái runtime lúc 14:59

- `airflow dags list-runs -d landing_batch_to_gold --state running`: `No data found`.
- Airflow Variable `aq_active_build`: `None`; `running_spark_writers()` trả
  `False`. Đây chỉ là quan sát tại thời điểm kiểm tra, không bảo đảm trạng thái
  sau này. Không có pytest/spark-submit đang thấy trên host lúc kiểm tra; vẫn
  phải kiểm tra container/runtime lại trước mọi hành động.
- DAG `landing_batch_to_gold.py` mới đã được DagBag nạp trực tiếp, không báo lỗi;
  có 22 task và đã kiểm tra render command giả lập. `airflow dags list-import-errors`
  từng trả `No data found`. Scheduler mount DAG trực tiếp, nên định nghĩa mới có
  thể đã hiển thị trong Airflow dù code chưa được kiểm thử toàn luồng.
- Không trigger DAG hay chạy backfill thật trong lượt làm này. Một vài kiểm thử
  MinIO ngắn **đã tạo object thử được giữ lại** trong prefix
  `bronze/acceptance/legacy_copy/` và `bronze/legacy/acceptance/legacy_copy/`,
  bao gồm ít nhất một batch có sidecar. Không xóa chúng. Các kiểm thử Spark
  khác dùng warehouse tạm cục bộ; hai message đầu của 20 file CAMS được đọc từ
  Landing thật, không sửa nguồn.
- `/tmp/cams-before-dag-cleanup.tar.gz` còn tồn tại tại thời điểm ghi, là backup
  tạm cũ; không bảo đảm tồn tại sau reboot và không tự khôi phục toàn bộ.

## Những gì đã thay đổi

### Silver cũ và Bronze

- `spark/jobs/silver/`, `spark/jobs/bronze/` được khôi phục từ Git
  `cec7b4c^`, gồm cả `cams_physics.py` (file này không có trong bản audit txt,
  nhưng **có** trong Git). Schema ở `spark/jobs/silver/legacy_silver.sql` vì
  thư mục `lakehouse/silver` hiện thuộc `nobody:nogroup`, không ghi được bằng
  user hiện tại. Các job cũ mặc định đọc schema ở đường dẫn jobs này.
- `legacy_silver.sql` giữ cube CAMS cũ dạng một dòng/time/grid với 20 mảng, và
  thêm `nessie.silver.cams_message_metadata`. `cams_bronze_to_silver.py` ghi
  metadata từng message, bao gồm `uvRelativeToGrid`, để phục vụ lineage và gió
  của Gold hiện tại. Dữ liệu legacy đã tồn tại trước thay đổi **không tự có**
  metadata này; cần ingest lại hoặc có migration/backfill được kiểm chứng.
  Metadata và cube được ghi thành các MERGE riêng, nên consumer phải kiểm tra
  batch/run khớp và chỉ đọc run `succeeded`; adapter đang kiểm tra điều này.
- `spark/jobs/lakehouse/legacy_ingest.py` gọi job Silver cũ trong Spark session
  hiện tại, tạo bản mirror bất biến của Bronze gốc, kiểm tra SHA-256/kích
  thước, tạo/đọc lại `_file_metadata` và `_ingestion_manifest`. Sidecar dùng
  `modification_time=NULL` vì thông tin này không có trong inventory hiện tại;
  không tự tạo timestamp sửa file. Mirror hỏng/thiếu sidecar được giữ nguyên,
  retry vào prefix `attempt=...` mới, không ghi đè/xóa. `CAMS/EAC4` dùng
  `source_version=EAC4-hourly-v1`, cho dataset ID
  `5ca22d69be491cfe59e338e641c6b2238fbfb9555358ae440e0ce1e05c4c5f5f`.
  Cần tiếp tục kiểm thử lỗi copy, sidecar một phần, retry và concurrent failure
  trên acceptance namespace riêng.

### Adapter và snapshot

- `legacy_waqi.py`: đọc các bảng WAQI lịch sử cũ theo snapshot, đối chiếu
  inventory Bronze, run thành công, mapping biến, ngày Việt Nam/UTC; tạo staging
  `aq_silver.location`, `series`, `observation` cho Gold hiện tại. Đã sửa
  chuyển INT AQI cũ sang Python float cho Spark `DOUBLE`.
- `legacy_emissions.py`: đọc aggregate/point source, giữ giá trị âm, đơn vị
  chưa xác minh, lineage, ID Gold; chuyển `period_end` cũ bao gồm ngày cuối
  sang cận trên loại trừ. Staging vào `aq_silver.emission`.
- `legacy_geography.py`: ghép các geometry theo file nguồn, phân biệt mainland
  và hai thành phần Hoàng Sa/Trường Sa, dựng ID/boundary cho Gold. Hai dataset
  hành chính được ingest theo thứ tự open-admin trước provinces. Adapter hiện
  **fail closed** khi geography thay đổi so với hiện tại; chưa hỗ trợ rebuild
  đầy đủ phụ thuộc trong nhánh này. Cần kiểm tra parity trên dữ liệu thật.
- `legacy_cams.py`: chuyển cube rộng thành từng metric theo hợp đồng hiện tại,
  tái tạo ordered grid ID, kiểm tra metadata/run/batch và file provenance.
  `materialize_pinned` từ chối scope có hàng CAMS hiện có không được biểu diễn
  trong Silver cũ, không tự xóa chúng. Kiểm tra thêm correction, ranh giới
  chunk, halo 11 giờ, dữ liệu thiếu và ảnh hưởng của MERGE/snapshot.
- `legacy_snapshots.py`: capture/validate/read snapshot Iceberg cho WAQI,
  emissions, geography, CAMS; bind vào build contract và xác minh còn đọc được
  trước activation. `core.validate_build_contract` yêu cầu manifest tương ứng
  cho các scope Silver legacy. Publication của `aq_silver`/`aq_gold` vẫn dùng
  cơ chế hiện tại; `aq_silver` **vẫn tồn tại làm staging tương thích**, không
  phải đã xóa hoàn toàn.
- `legacy_workflow.py` nối các adapter với phase build; `run.py` có tùy chọn
  `--legacy-silver`, kiểm tra không trộn `legacy-v1` và `current-v1`. Các
  Silver source và CAMS Gold đã được gọi từ nhánh này. `reference_admin` là
  scope Bronze/Silver riêng, bắt buộc hoàn tất trước Silver `geography`.
- CAMS Gold legacy đọc source inventory từ scope Silver đã ghim thay vì hash lại
  toàn bộ Landing GRIB trong từng chunk Gold. Bronze/Silver vẫn kiểm tra nguồn;
  Silver CAMS cũ vẫn đọc **toàn bộ archive**, không chỉ khoảng Gold.
- `core.definition_files()` hiện bao gồm `silver/*.py` và `legacy_silver.sql`
  cho mọi build, kể cả daily/non-legacy. Điều này thay definition hash so với
  trước; cần đánh giá ảnh hưởng đến retry, daily và staged build. Không resume
  build cũ qua definition khác. Đã cập nhật đường tương đối trong
  `tests/historical_scaling_integration.py`.

### Airflow và khóa

- `airflow/dags/landing_batch_to_gold.py` đã chuyển về hai TaskGroup có 5 task
  nguồn mỗi nhóm, `reference.administrative_divisions` trước
  `reference.vietnamese_provinces_database` tại Silver. Sau Silver có branch
  `no_gold` / `publish_native_gold`, mapped 14-day CAMS Gold và
  `validate_and_publish`. `DEFAULT_FULL_RUN_CONF` mặc định 2003-01-01 đến trước
  2026-01-02; `publish_gold:false` dừng sau Silver. DAG luôn chọn 5 nguồn và
  `legacy_silver=true` trong `resolve_landing`. Có thể override ngày/chunk
  bằng object `gold` như trong `docs/operations/BACKFILL.md`.
- `lakehouse_airflow.py` gắn label `aq.lakehouse.writer=true` cho container task.
  `lakehouse_workflows.py` kiểm tra Docker proxy trước khi nhả khóa; lượt mới
  chỉ thu hồi lease cũ khi DagRun cũ `success/failed`, không còn task đang hoạt
  động, và Docker không báo writer. Có fallback nhận diện container Spark task
  cũ không có label, loại trừ compose master/worker. Lỗi Docker proxy giữ khóa.
  **Chưa kiểm thử integration đầy đủ trường hợp scheduler/Docker race, task bị
  đánh dấu failed bên ngoài, deferred/queued, process Spark chạy thủ công bên
  trong master/worker hoặc proxy gián đoạn.** Không coi phép liệt kê container
  là chứng minh tổng quát mọi writer đã dừng. Kiểm tra kỹ trước khi tin tưởng
  tự động thu hồi khóa trong production.
- Airflow DAG được render thử: 5 Bronze, 5 Silver và command `--legacy-silver`
  tương ứng, cấu hình mặc định 601 Gold chunks. Chưa chạy DAG thật, không có
  kiểm thử Airflow orchestration/retry thực tế qua DockerOperator.

## Kiểm thử đã thực hiện và giới hạn

- Một lượt unit/nhánh điều phối: **68 passed, 3 subtests passed** cho Airflow,
  adapter, dimensional contract, CAMS computation và mocked `run.main` build
  flow. Lượt này diễn ra **trước** lần bổ sung `ensure_batch`/sidecar cuối;
  phải chạy lại toàn bộ sau khi tiếp nhận. Có các lượt unit nhỏ hơn sau một số
  thay đổi. `test_legacy_build_flow.py` mock Spark, publication, các adapter và
  archive: nó kiểm tra thứ tự/contract, không chứng minh tích hợp Spark thật.
- Spark/Iceberg warehouse tạm: WAQI cũ -> staging -> `analytics.native` Gold
  đạt với một CSV; emissions cũ -> staging đạt với hai CSV giả; geography với
  34 province/2 đảo giả và hai nguồn hành chính đạt; CAMS với **2 message thật
  mỗi trường** -> legacy cube -> canonical staging đạt; publication với snapshot
  giả, lỗi trước pointer và activation đạt. Một unit test đưa 36 giờ cube giả
  qua tính toán CAMS hiện tại. Không so sánh đầy đủ hai chiều tất cả Gold/API,
  không chứng minh OOM/performance hay toàn bộ historical data.
- Kiểm thử MinIO acceptance: mirror một file nhỏ, đọc lại sidecar và replay đạt.
  Dữ liệu thử để lại như mục runtime. Kiểm thử Hadoop copy local cũng đạt.
- `backend/tests/test_gold.py` đã được thử nhưng bị ngắt khi test bị treo/chờ;
  không có kết quả toàn suite, không khẳng định pass. Không sửa backend API.
- Các script `legacy_*_end_to_end.py` nằm trong
  `spark/jobs/lakehouse/tests/`. Chúng dùng `legacy_local_fixture.py` để mock
  mirror/sidecar khi chạy local; **không** kiểm thử hoàn toàn S3 lẫn tất cả
  phases trong một lần. Sau thay đổi `ensure_batch`, các script local đã được
  điều chỉnh fixture nhưng chưa chạy lại toàn bộ.

Lệnh unit tham khảo từ workspace (kiểm tra lại môi trường trước khi chạy):

```bash
PYTHONPATH=spark/jobs/lakehouse:.:airflow/dags backend/.venv/bin/python -m pytest -q \
  airflow/tests spark/jobs/lakehouse/tests/test_legacy_build_flow.py \
  spark/jobs/lakehouse/tests/test_legacy_ingest.py \
  spark/jobs/lakehouse/tests/test_legacy_snapshots.py \
  spark/jobs/lakehouse/tests/test_legacy_cams.py \
  spark/jobs/lakehouse/tests/test_legacy_waqi.py \
  spark/jobs/lakehouse/tests/test_legacy_emissions.py \
  spark/jobs/lakehouse/tests/test_legacy_geography.py \
  spark/jobs/lakehouse/tests/test_dimensional_contract.py \
  spark/jobs/lakehouse/tests/test_recovered_materialization.py
PYTHONPATH=spark/jobs/silver backend/.venv/bin/python -m pytest -q \
  spark/jobs/silver/tests/test_cams_cube.py \
  spark/jobs/silver/tests/test_cams_physics.py \
  spark/jobs/silver/tests/test_supabase_transform.py
```

Ví dụ kiểm thử Spark ngắn trong warehouse tạm (CAMS đọc 2 message đầu của mỗi
file thật, không ghi source). Không chạy benchmark dài/full backfill thay người
 dùng; với job dài hãy chuẩn bị lệnh và báo cáo `.md` để người dùng tự chạy:

```bash
docker compose exec -T -e PYTHONPATH=/opt/spark/work-dir/jobs/lakehouse \
  spark-master /opt/spark/bin/spark-submit --master 'local[1]' \
  /opt/spark/work-dir/jobs/lakehouse/tests/legacy_waqi_end_to_end.py
```

Các script tương tự: `legacy_emissions_end_to_end.py`,
`legacy_geography_end_to_end.py`, `legacy_cams_end_to_end.py`,
`legacy_publication_end_to_end.py`, `legacy_snapshot_spark_integration.py`.
`legacy_bronze_minio_integration.py` **tạo object acceptance được giữ lại**;
không chạy tùy tiện hoặc dọn object sau test nếu chưa được phép.

## Việc tiếp theo, theo thứ tự an toàn

1. Rà toàn bộ diff và untracked; chạy lại unit/kiểm thử ngắn sau thay đổi
   sidecar cuối. Kiểm tra lại DAG import/render, definition hash và runtime.
2. Thực hiện một acceptance thực sự cách ly cho **toàn bộ** 5 nguồn Landing,
   Bronze sidecar -> Silver cũ -> adapter -> Gold/dim/fact -> validate ->
   publication, không dùng bảng/location production. So sánh hai chiều kết quả
   khoa học, ID, đơn vị, thời gian, nguồn, null, boundaries, gió, AQI, API; có
   case biên ngày/tháng nhuận, halo/chunk và correction. Phải kiểm thử retry,
   partial mirror, failed Silver, snapshot hết hạn, publication failure, race
   của lease và chạy lại cùng/new DagRun. Không chỉ dựa vào mock.
3. Chuyển provider trực tuyến sang Silver cũ và tích hợp vào daily build một
   cách có bằng chứng. `spark/jobs/silver/supabase_bronze_to_silver.py` đã được
   khôi phục, nhưng **chưa được gọi** từ daily workflow. Cẩn thận: code cũ
   `latest_waqi_records` chọn bản thu thập mới nhất, trong khi Gold hiện tại có
   chính sách revision/supersession/quarantine rõ ràng; API Ninjas cũ còn có
   logic ánh xạ tỉnh và yêu cầu AQI khác luồng hiện tại. Không thay thế mù quáng
   hoặc giả định chúng tương đương. Kiểm thử inventory, missing/partial,
   duplicate/conflict, mapping/location, thời gian, đơn vị và lineage; Gold/API
   phải giữ contract hiện tại. Chưa có code provider bridge được viết.
4. Đánh giá lại việc Gold cũ/current hoạt động trên dữ liệu thực và các schema
   hiện hữu, đặc biệt old `cams_message_metadata` chưa có cho lịch sử đã load,
   geography migration, xung đột catalog/ownership, retention snapshot và
   `definition_files()` mới. Chuẩn bị migration rõ ràng nếu cần; không dùng
   `CREATE TABLE IF NOT EXISTS` để giả định schema hiện hữu tự cập nhật.
5. Chuẩn bị benchmark/acceptance lớn và lệnh cho người dùng **tự chạy**, không
   tự chạy full history. Cube rộng từng gần 2 GiB và chậm hơn phương án current
   trong một benchmark cũ; không khẳng định DAG an toàn về RAM hoặc nhanh hơn.
   `docs/operations/BACKFILL.md` ghi rõ Silver CAMS đọc toàn bộ archive ngay cả
   khi chọn Gold 1 ngày. Xem báo cáo cũ trong `docs/CAMS_HANDOFF.md`.
6. Chỉ sau khi các bước trên đạt mới xác nhận DAG chạy được, cung cấp cấu hình
   cụ thể cho người dùng; không tự trigger hoặc publish production.
