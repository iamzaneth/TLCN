# Ước lượng Landing → Gold từ hai job mẫu — 13/11/2026

**Số đo lịch sử trước khi tách GRIB theo năm.** Hai fixture dùng archive nhiều
năm và chỉ tới hai Gold chunk; công thức Silver và ETA phía dưới không áp dụng
trực tiếp cho Landing `{biến}/{năm}.grib` hiện tại. Lần chạy thật 2024–2025
và nút thắt Gold được ghi tại [bàn giao CAMS](../CAMS_HANDOFF.md).

Lượt đo tiếp theo: [so sánh local[1] và local[4]](LEGACY_LOCAL4_TIMING.md).
Các số đo và ngoại suy bên dưới dùng cấu hình local[1] ban đầu.

Đã chạy **đúng hai Spark application**, không trigger DAG hoặc chạy full history.
Hai job đều PASS và đã dừng service, giữ nguyên Bronze/Silver/Gold/snapshot/báo cáo.
Đây là ước lượng cold build với hạ tầng đã sẵn sàng, không phải thời gian replay
unchanged hoặc kết quả chạy hết lịch sử.

## Kết quả chính

Với giả định chi phí mỗi chunk tiếp tục như mẫu, toàn phạm vi mặc định 2003-01-01
đến trước 2026-01-02 ước **21.5–33.1 giờ** (khoảng 1–1,5 ngày).
**Đây là kịch bản chi phí ổn định, chưa phải ETA có thể cam kết.** Code hiện tại
vẫn kiểm tra/projection dữ liệu đã tích lũy; mẫu mới chỉ tới hai chunk, trong khi
full cần 601 chunk nối tiếp nhau.

Nếu chi phí mỗi chunk tăng đều để chunk cuối đắt gấp 3 hoặc 5 lần mẫu steady,
kịch bản tổng lần lượt khoảng **43.2 giờ** và **62.6 giờ**.
Các mức tăng này là phân tích độ nhạy, không phải giới hạn đã đo hoặc khoảng
sai số thống kê. Không thể bảo đảm full run nằm trong 2–3 ngày.

Trong mẫu 28 ngày, chunk 2 tăng từ 108.17s lên 116.53s khi metric rows tăng
263.296 → 525.096. Riêng tổng thời gian reconcile dim/fact tăng 11,52 → 16,87s.
Nếu máy móc kéo dài mức tăng 8.35s cho từng chunk kế tiếp, tổng thành
**18.4 ngày**. Hai điểm đo có cache/JIT/IO nên không đủ để dùng con số
này làm dự báo. Nó cho thấy vì sao không được khẳng định lấy một chunk nhân
601 là thời gian hoàn thành chắc chắn. Full có thể kéo dài nhiều ngày hoặc
hàng tuần, hoặc dừng vì tài nguyên trước khi hoàn tất; hai job không kiểm định
được những trường hợp đó.

## Khối lượng và cấu hình

- CAMS: 20 file, 7,853,580,144 byte (7.85 GB), 201,622 message/file,
  tổng 4,032,440 message. Đếm theo độ dài GRIB header, không decode/ingest toàn bộ.
- Mốc đầu 2003-01-01 00:00 UTC, mốc cuối 2025-12-31 21:00 UTC. Lưới 23 × 25 = 575 điểm.
- Gold mặc định 8,402 ngày, 600 chunk đủ 14 ngày và một chunk cuối 2 ngày.
- Spark 3.5.4, driver heap 2 GiB, `local[1]`, cùng máy 20 logical CPUs / khoảng
  14,8 GiB RAM. DAG dùng pool `iceberg_writer` một slot; không chia thời gian
  cho 20 CPU hoặc giả định chạy song song 601 chunk.
- Mẫu cắt nguyên byte message, không downsample lưới hoặc dùng geometry giả.
  File gốc chỉ đọc; fixture và catalog đều tách khỏi production.
- Một application mẫu gọi nhiều phase trong cùng Spark session. DAG thật
  tách task thành Spark process riêng; mô hình cộng 5–15s/chunk cho startup/
  catalog/definition bookkeeping chưa nằm trong phép đo Gold. Đây là phần bù
  ước lượng, không cộng nguyên replay 19,24s vì replay đã gồm validation.

## Hai job đã đo

| Hạng mục | Job 1: Gold 14 ngày + static thật | Job 2: Gold 28 ngày, chỉ CAMS + địa giới thật |
| --- | ---: | ---: |
| Spark app wall time | 719.50s (11.99 phút) | 298.89s (4.98 phút) |
| Archive CAMS mẫu | 384 mốc giờ, 16 ngày | 720 mốc giờ, 30 ngày |
| Bronze CAMS | 0.55s | 0.71s |
| Silver CAMS, gồm mirror/sidecar/verify/decode/MERGE/pin | 21.65s | 36.30s |
| Gold chunk 1: CAMS, period aggregates, dim/fact, validation | 163.03s | 108.17s |
| Gold chunk 2 | — | 116.53s |

Job 1 dùng đủ static thật: WAQI 17 CSV / 862.249 byte; emissions 3 CSV /
7.044.783 byte; reference admin 11 file / 3.699.001 byte; geography 3.363 file /
632.822.545 byte. Bronze geography 82.84s, Silver
geography 170.88s, Silver WAQI 131.94s,
Silver emissions 16.36s, Gold native 83.77s.
Job 2 không lặp static; setup geography thật qua adapter current mất
5.90s. Hai mẫu khác số native rows và trạng thái
cache nên không xem chúng là hai lần đo cùng workload để tính confidence interval.

Job 1 có 206.083 observation và 439.654 metric_period rows sau Gold. Trong
CAMS-only job 2, metric_period rows tăng 263.296 → 525.096. Đỉnh lấy mẫu của
container Spark job 1 khoảng 4,60 GiB, gồm master baseline + Python + JVM;
không phải peak JVM heap và không chứng minh an toàn RAM ở full history.

## Công thức ngoại suy

Silver có ngưỡng flush 512 timestep: mẫu đầu một batch, mẫu sau hai batch.
Với N là timestep của một field:

```text
T_silver(N) ≈ 4.895 + 0.043623 × N  (giây)
T_silver(201622) ≈ 2.44 giờ
```

Nếu dùng nguyên tốc độ giây/timestep của mẫu (không trừ overhead), kết quả
Silver cao nhất là 3.16 giờ. Vì vậy mốc tham khảo Silver
**2.4–3.2 giờ** vẫn phụ thuộc giả định cost/MERGE không tăng
khi catalog lớn lên. Full sẽ có 394 batch Silver, chưa được chạy.

Bronze CAMS ngoại suy theo byte khoảng 1.6–4.8 phút;
không phải phép đo truyền đủ 7,85 GB. Phần static/setup/publication cố định
tham khảo 8.9 phút. Gold chiếm phần lớn tổng ước lượng:

```text
T_full = T_static + T_bronze_CAMs + T_silver_CAMS
         + tổng 601 lần (T_gold_chunk + overhead process/task)
```

Gold mẫu đã bao gồm validation và projection; không cộng chúng thêm lần nữa.
`analytics.aggregate/metric_aggregates` của benchmark quét toàn mẫu; DAG có
filter affected series/year ở một số bước. Projection và validation vẫn có
các bước đọc lịch sử; năm/tháng/partition, snapshot count, Spark spill, IO và
file rewrite tại quy mô lớn chưa được hiệu chỉnh bởi hai mẫu này.

**Chọn Gold một ngày hoặc 14 ngày không làm Silver CAMS cũ chỉ đọc bấy nhiêu
ngày.** Nếu dùng nguyên Landing archive và cần dựng Silver lần đầu, vẫn phải
cộng toàn thời gian Silver archive. Thời gian 12 phút là fixture đã cắt riêng,
không được dùng làm ETA cho chọn 14 ngày trên toàn bộ GRIB production.

## Bằng chứng và khả năng chạy lại

- `reports/legacy-timing/inventory-20261113.json`: số message, byte, grid, đầu/cuối 20 field.
- `reports/legacy-timing/20261113-job14/`: result.json, report.md, execution.log, resource samples, stop.log.
- `reports/legacy-timing/20261113-job28-recovered/`: kết quả job thứ hai, cùng loại artifact.
- `reports/legacy-timing/estimate-20261113.json`: các hệ số và kịch bản có thể tính lại.
- Plans: `.local/cleanroom-legacy-timing-20261113-14/plan.json` và
  `.local/cleanroom-legacy-timing-20261113-28-v3/plan.json`. Các receipt
  `timing-job-started.json` chứng minh chỉ hai lần khởi chạy application.
- Một lần chuẩn bị hạ tầng trước job 2 FAIL do GCP metadata auto detection
  của Nessie chờ network. **Zero Spark application** trong lượt này; log được
  giữ ở `20261113-job28/`. SDK trong image xác nhận property disable provider;
  clean room mới tắt riêng `GCPResourceProvider`. Không đổi thuật toán Spark,
  không sửa frozen plan cũ, không tính thời gian lỗi hạ tầng vào runtime xử lý.

Chạy lại chỉ khi có yêu cầu mới, dùng output/plan mới; không vượt hai job trong
lượt đo này. Công cụ: `prepare_legacy_acceptance.py --benchmark-days 14/28
--real-static` và `measure_legacy_timing.py`; job 2 thêm `--cams-only`.
Không có full-history mode hoặc trigger DAG trong công cụ đo này.
