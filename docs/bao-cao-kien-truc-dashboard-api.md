# Tổng hợp kiến trúc, API và dashboard phục vụ báo cáo

> Phạm vi rà soát: source code trong repository tại ngày 03/11/2026.  
> Quy ước trạng thái: **Đã triển khai** = có đường chạy trong runtime; **Đã có khung** = có code/UI nhưng chưa được cấp dữ liệu đầy đủ; **Thiết kế/tài liệu** = được mô tả nhưng không nên trình bày như kết quả runtime đã xác minh.

## Kết luận nhanh

- Đường cung cấp dữ liệu dashboard thực tế là **Gold Iceberg trên MinIO → Trino → FastAPI → React**.
- PostgreSQL trong `docker-compose.yml` chỉ là cơ sở dữ liệu metadata của Airflow, **không phải nguồn truy vấn dashboard**. Pipeline Supabase có đọc PostgreSQL/S3 ở phía nguồn thu thập, nhưng Backend ứng dụng không truy vấn Supabase/PostgreSQL.
- Backend chỉ đăng ký nguồn runtime `gold`; không tự rơi về sample hay mock khi Trino/Gold lỗi. Lỗi nguồn trả HTTP 503.
- Frontend gồm dashboard User, dashboard Admin chất lượng không khí, trang Admin phát thải và trang chi tiết tỉnh. Bản đồ dùng Leaflet; biểu đồ đường/cột được vẽ bằng SVG React nội bộ.
- Hiện **chưa có xác thực/phân quyền cho ứng dụng**: không JWT, không Supabase Auth, không middleware kiểm tra role. `/admin` chỉ là URL giao diện và các API `/api/admin/*` đang công khai như API User.
- `Priority Areas` đã có component và phép chiếu ở Frontend, nhưng repository Gold hiện trả mảng rỗng. Không nên khẳng định chức năng này đã có dữ liệu vận hành.
- Repository không chứa ảnh chụp dashboard. Việc chụp ảnh runtime chưa được thực hiện trong lần rà soát này vì không truy cập được Docker daemon và dashboard cần Trino cùng Gold publication thật.

## 4.2.1. Kiến trúc tổng thể Data Lakehouse – Backend – Frontend

### Sơ đồ kiến trúc triển khai

```mermaid
flowchart LR
    subgraph Sources["Nguồn dữ liệu"]
        CAMS["CAMS/GRIB"]
        CT["Climate TRACE"]
        WAQI["WAQI lịch sử"]
        REF["Dữ liệu địa giới tham chiếu"]
        SUPA["Supabase S3 + collection_runs<br/>WAQI/API Ninjas live"]
    end

    subgraph Orchestration["Điều phối và xử lý"]
        AF["Airflow"]
        SP["Spark 3.5.4"]
        B["Bronze"]
        S["Silver"]
        G["Gold facts/marts"]
    end

    subgraph Lakehouse["Lakehouse"]
        M["MinIO<br/>Iceberg Parquet/Zstd"]
        N["Nessie catalog/version"]
        T["Trino 476<br/>catalog iceberg"]
    end

    subgraph App["Tầng ứng dụng"]
        API["FastAPI<br/>repository/service/schema"]
        FE["React + TypeScript + Vite"]
        U["Dashboard User"]
        A["Dashboard Admin"]
    end

    Sources --> AF
    AF --> SP --> B --> S --> G
    B & S & G --> M
    SP --> N
    N --> T
    M --> T
    T -->|"HTTP /v1/statement; SQL có FOR VERSION AS OF"| API
    API -->|"JSON /api/*"| FE
    FE --> U
    FE --> A

    PG["PostgreSQL"] -. "chỉ lưu metadata Airflow;<br/>không phục vụ dashboard" .-> AF
```

### Vai trò các thành phần

| Thành phần | Vai trò thực tế | Bằng chứng chính |
| --- | --- | --- |
| Airflow | Điều phối Landing/Supabase → Bronze → Silver → Gold; chạy Spark qua DockerOperator | `airflow/dags/*.py` |
| Spark | Chuẩn hóa, QC, tổng hợp không gian, tính AQI, tạo fact/mart và publication | `spark/jobs/silver/`, `spark/jobs/gold/` |
| MinIO | Object storage của Iceberg tại `s3a://lakehouse/<schema>/<table>` | `spark/config/spark-defaults.conf`, `docker/trino/etc/catalog/iceberg.properties` |
| Nessie | Iceberg catalog và version/reference `main` | cấu hình Spark/Trino và service `nessie` |
| Trino | Lớp SQL đọc Gold cho Backend | `backend/app/repositories/gold/client.py` |
| PostgreSQL | Metadata database cho Airflow; một kết nối nguồn Supabase chỉ được DAG audit dùng | `AIRFLOW__DATABASE__SQL_ALCHEMY_CONN`, `audit_supabase_collection_runs()` |
| FastAPI | Chọn publication/timeline, dựng SQL, kiểm tra tính tương thích, trả JSON | `backend/app/main.py`, `backend/app/repositories/gold/` |
| React/Vite | Gọi API, đồng bộ bộ lọc, trực quan hóa và xuất CSV/biểu đồ | `frontend/src/` |

### Luồng Gold đến ứng dụng

1. Spark tạo các bảng Gold Iceberg và kiểm tra chất lượng.
2. Pipeline công bố `gold_release` và timeline bất biến, trong đó lưu ánh xạ tên bảng → Iceberg snapshot ID.
3. Backend resolve `gold_timeline_current` hoặc release đã chọn đúng một lần cho request.
4. Mỗi bảng được đọc bằng cú pháp `iceberg.gold.<table> FOR VERSION AS OF <snapshot_id>`; do đó cùng một response không trộn table head mới với publication cũ.
5. Repository biến dữ liệu long-grain theo pollutant thành response dashboard dạng wide theo tỉnh–thời gian.
6. Frontend gọi `/api/dashboard`, `/api/admin/dashboard` hoặc API Gold chi tiết, sau đó tính view model hiển thị mà không tính lại AQI.

## 4.2.2. Cơ chế truy vấn và cung cấp dữ liệu

### Nguồn dữ liệu Backend

Nguồn runtime duy nhất hiện được factory chấp nhận là `DASHBOARD_DATA_SOURCE=gold`. `Settings` mặc định kết nối `GOLD_TRINO_URI=http://127.0.0.1:8083`, user `gold_api`, schema `gold`, channel `air_quality`. Nếu cấu hình nguồn khác, factory ném `ValueError`; nếu Gold/Trino không sẵn sàng, API trả 503.

Thư mục `backend/app/repositories/parquet/`, `backend/app/etl/` và `backend/data/samples/` chỉ phục vụ nghiên cứu/kiểm thử cô lập. `DASHBOARD_PARQUET_PATH` vẫn tồn tại trong settings nhưng không có nhánh runtime nào đăng ký Parquet.

### Cách truy vấn

- `TrinoClient` gửi SQL tới `POST /v1/statement`, theo `nextUri` để lấy các trang kết quả, đặt `X-Trino-User` và timezone UTC.
- Deadline mặc định 30 giây; chặn `nextUri` khác host; giới hạn tối đa 200.000 dòng trong client.
- Repository kiểm tra identifier, escape literal, bắt timestamp phải có UTC offset và áp dụng limit theo endpoint.
- `GoldServingRepository.resolve()` đọc release/timeline publication, giải mã `output_snapshots_json`, rồi pin snapshot cho mọi bảng.
- Dữ liệu giờ/ngày/tháng đọc lần lượt từ `mart_air_quality_hourly`, `mart_air_quality_daily`, `mart_air_quality_monthly`.
- Bản đồ dùng `dim_location` làm spine và `LEFT JOIN` mart giờ để tỉnh thiếu dữ liệu vẫn xuất hiện; code yêu cầu đúng 34 mã tỉnh.
- Backend kiểm tra một dashboard chỉ chứa một source và một bộ ngữ nghĩa tương thích (cadence, temporal/spatial support, profile, AQI method).
- GZip được bật cho response từ 1.000 byte.

### Tổng hợp và chuyển đổi dữ liệu

| Phép xử lý | Nơi thực hiện | Quy tắc |
| --- | --- | --- |
| Chuẩn hóa/QC/AQI/materialize mart | Spark Gold | Không thực hiện lại trong Frontend |
| Ghép history qua nhiều release | Backend Gold history | Theo timeline, compatibility lane và snapshot đã pin |
| Pivot 6 pollutant | Backend `GoldDashboardRepository` | Một record wide cho mỗi tỉnh × mốc thời gian |
| Trung bình nồng độ | Gold mart và view model | Dùng `concentration_sum/valid_hours` hoặc trọng số `metric_sample_counts` |
| AQI | Gold | Không trung bình AQI giữa tỉnh hoặc để tạo AQI tháng |
| YoY Admin | Frontend | Chỉ so các slot tỉnh–lịch có PM2.5 hợp lệ ở cả hai năm |
| Cache | Frontend | TTL 15 giây, tối đa 8 query hoặc 60.000 trend rows; hủy request không còn subscriber |

Response dashboard chính gồm `provinceSnapshots`, `dashboardTrendRecords`, `emissionRecords`, `emissionSectors`, `metadata`; Admin bổ sung `priorityAreas` và `annualProvinceSummaries`. Field Python snake_case được Pydantic chuyển sang camelCase cho Frontend.

## 4.2.3. Thiết kế Backend API

### Framework và cấu trúc

- Framework: FastAPI + Pydantic + Uvicorn.
- `app/api/routes/`: khai báo router theo nhóm health, dashboard, Gold và admin-emissions.
- `app/services/`: facade dashboard, analytics, temporal validation và phép chiếu Admin.
- `app/repositories/gold/`: Trino client, publication/timeline, SQL history, calendar, model AQI, emissions.
- `app/schemas/`: response model và alias camelCase.
- `app/core/config.py`: cấu hình môi trường.

### Danh sách endpoint

| Method và endpoint | Tham số chính | Response/chức năng | Nguồn chính |
| --- | --- | --- | --- |
| `GET /api/health` | — | `{ "status": "ok" }` | Không kiểm tra Trino |
| `GET /api/dashboard` | `resolution`, `start`, `end`, `source`, `series_id`, `method_version`, `applicability_profile`, `compatibility_id`, `timeline_id` | `DashboardData` cho User | Gold history/marts |
| `GET /api/admin/dashboard` | như dashboard | `AdminDashboardData` | Gold history/marts |
| `GET /api/dashboard/analytics` | tỉnh, metric, year/month/date range và temporal query | summary, ranking, timeline | Dashboard projection |
| `GET /api/gold/air-quality` | resolution, time, pollutant, admin, release, limit | `GoldResponse` theo một release | mart hourly/daily/monthly |
| `GET /api/gold/map` | pollutant, `at`, source/series/method/profile/lane | snapshot đủ 34 tỉnh | `dim_location` + mart hourly |
| `GET /api/gold/source-quality` | release | QC theo ngày | `mart_source_quality_daily` |
| `GET /api/gold/admin/summary` | release | mean có trọng số mẫu, số series-day AQI | mart daily |
| `GET /api/gold/native/emissions` | pollutant, kỳ, cấp tổng hợp, năm, source type, limit | native quantity | emission native facts |
| `GET /api/gold/history` | resolution, time, pollutant, admin/source/series/method/profile/lane/timeline, cursor, limit | lịch sử phân trang | timeline + mart snapshots |
| `GET /api/gold/history/catalog` | — | timeline và segment catalog | publication tables |
| `GET /api/gold/history/aqi-distribution` | time/admin/source/lane/timeline/method | phân bố category AQI ngày | history summaries |
| `GET /api/gold/history/quality` | time/source/lane/timeline | expected/valid/missing/invalid | quality summaries |
| `GET /api/gold/provinces/{admin_code}/aqi-calendar` | `months` 1–12, end và semantic filters | lịch AQI ngày | Gold history/calendar |
| `GET /api/gold/environmental` | bắt buộc admin, release, time | metric môi trường cùng snapshot | environmental fact |
| `GET /api/gold/model-aqi` | bắt buộc start/end; resolution, admin, timeline, lane, limit, method | AQI mô hình | model AQI facts |
| `GET /api/admin/emissions/catalog` | — | kỳ, pollutant, source type, sector có sẵn | emission native facts |
| `GET /api/admin/emissions/overview` | pollutant, month/year, year, sector, release | total, YoY, sector, trend, subsector | aggregate native fact |
| `GET /api/admin/emissions/sources` | pollutant, year, source type, sector, search, page/page size, release | danh sách nguồn phân trang | source native fact |

### Ví dụ request/response rút gọn

```http
GET /api/dashboard?resolution=daily&start=2026-10-01&end=2026-10-31&source=cams&compatibility_id=<lane>
```

```json
{
  "provinceSnapshots": [{
    "provinceCode": "01", "provinceName": "Hà Nội",
    "aqi": 84, "pm25": 31.2, "qualityStatus": "ok"
  }],
  "dashboardTrendRecords": [{
    "provinceCode": "01", "date": "2026-10-01",
    "pm25": 30.1, "aqi": 82,
    "metricSampleCounts": { "pm25": 24 }
  }],
  "emissionRecords": [],
  "emissionSectors": [],
  "metadata": {
    "source": "cams", "timezone": "Asia/Ho_Chi_Minh",
    "publishedTimelineId": "...", "compatibilityId": "...",
    "metrics": { "pm25": { "unit": "µg/m³" } }
  }
}
```

Response trên là ví dụ cấu trúc, không phải số liệu lấy từ một lần chạy đã xác minh. Lỗi query trả 422; mất publication/kết nối Trino trả 503.

## 4.3.1. Dashboard theo dõi chất lượng không khí (User)

Route chính: `/user`; chi tiết tỉnh: `/user/province/:code`.

### Thành phần giao diện

| Khối | Nội dung | Dữ liệu |
| --- | --- | --- |
| Bộ lọc | Độ phân giải, tỉnh, chỉ số, năm/tháng/khoảng ngày; preset giờ | `/api/dashboard` query params |
| Bản đồ Việt Nam | 34 tỉnh, chọn tỉnh, màu AQI | `provinceSnapshots`; GeoJSON cục bộ; Leaflet |
| Thẻ AQI/nồng độ | AQI tại phạm vi/mốc hoặc nồng độ khi AQI không có | snapshot và metadata |
| Chất ô nhiễm chính | PM2.5, PM10, PM1, NO₂, SO₂, CO, O₃ nếu nguồn có | metadata + trend records |
| Biểu đồ xu hướng | Đường theo giờ/ngày/tháng, để khoảng trống khi thiếu | `dashboardTrendRecords` |
| Lịch AQI tỉnh | Heatmap tối đa 12 tháng | `/api/gold/provinces/{code}/aqi-calendar` |
| So sánh khu vực/lịch sử | So sánh kỳ và năm tham chiếu | gọi lại `/api/dashboard` với scope khác |
| Bảng quan sát/CSV | Chi tiết theo tỉnh và thời gian | trend records |
| Trang tỉnh | Thông tin tỉnh, trend, lịch AQI, khí tượng/môi trường cùng mốc | dashboard + `/api/gold/environmental` |

KPI/giá trị chính là AQI, nồng độ pollutant đang chọn, số tỉnh có dữ liệu, chất lượng/coverage và thông tin nguồn–phương pháp. User không hiển thị Priority Areas hay phát thải.

### Ảnh dashboard User

Repository chưa có ảnh chụp. Vị trí đề xuất để bổ sung sau khi stack có Gold publication:

```text
docs/images/dashboard-user.png
```

Nên chụp toàn màn hình `/user` sau khi chọn một kỳ có dữ liệu; ảnh cần thấy bộ lọc, bản đồ, thẻ AQI/nồng độ và biểu đồ xu hướng. Không dùng dữ liệu giả mà không chú thích.

## 4.3.2. Dashboard hỗ trợ quản lý và ra quyết định (Admin)

Route `/admin` cung cấp dashboard chất lượng không khí; `/admin/emissions` là màn hình phát thải độc lập.

### KPI và chức năng Admin chất lượng không khí

1. Trung bình metric đang chọn, có trọng số theo số mẫu hợp lệ.
2. AQI tại mốc đã chọn; nếu nguồn có cadence nhưng không có AQI thì thay bằng độ phủ dữ liệu.
3. Tỉnh có giá trị metric cao nhất.
4. Số tỉnh có dữ liệu trong phạm vi lọc.
5. PM2.5 so với cùng kỳ năm trước, chỉ trên các slot tương ứng có dữ liệu ở cả hai kỳ.

Các trực quan gồm bản đồ AQI, trend chart, top 5 tỉnh bằng horizontal bar chart, bảng chi tiết, chất lượng nguồn và phân bố AQI. Các tab phân tích gồm Tổng quan, Chất ô nhiễm, Tỉnh/thành phố, Ngưỡng chất lượng không khí, Chất lượng dữ liệu và Lịch sử.

### Priority Areas và đánh giá địa phương

- Component `PriorityAreasTable` và model xếp xu hướng đã có.
- Khi có record, model dự kiến hiển thị PM2.5 trung bình, YoY, số ngày vượt ngưỡng, tổng phát thải, ngành chính và trend cho từng tỉnh.
- Tuy nhiên `GoldDashboardRepository.get_admin_dashboard()` hiện chủ động trả `priority_areas=[]`, `annual_province_summaries=[]`, `emission_records=[]` và `emission_sectors=[]`.
- Do đó tab “Tỉnh, thành phố/Priority Areas” hiện là **khung giao diện chưa được cấp dữ liệu từ endpoint dashboard Gold**. Số ngày vượt ngưỡng cũng chỉ được hiển thị khi có một năm đầy đủ.

### Dashboard phát thải

`/admin/emissions` đã có đường API riêng: chọn CO₂/PM2.5/SO₂, kỳ tháng/năm, năm, ngành và phân ngành; KPI tổng lượng native, so với cùng kỳ, số kỳ đã có dữ liệu, ngành cao nhất; biểu đồ trend/cơ cấu; bảng nguồn point-source hoặc GADM có tìm kiếm và phân trang. Đơn vị chưa xác minh vẫn để `NULL`, không tự ghi “tấn”.

### Ảnh dashboard Admin

Repository chưa có ảnh chụp. Vị trí đề xuất:

```text
docs/images/dashboard-admin.png
docs/images/dashboard-admin-emissions.png
```

Ảnh `/admin` nên thể hiện 5 KPI, bản đồ, trend và xếp hạng tỉnh. Nếu báo cáo mô tả phát thải, nên dùng ảnh riêng `/admin/emissions` và chú thích đây là module quản trị phát thải, không phải dữ liệu nhúng trong `/api/admin/dashboard`.

## 4.3.3. Trực quan hóa và phân tích theo không gian, thời gian

### Không gian

- `react-leaflet`/Leaflet hiển thị `vietnam-provinces.geojson`; nền thế giới lấy từ GeoJSON Natural Earth cục bộ, không gọi tile server.
- Dữ liệu gồm 34 tỉnh/thành. File có 36 geometry vì Hoàng Sa và Trường Sa hiển thị riêng nhưng dùng mã tỉnh chủ quản.
- Bản đồ lấy tỉnh từ `dim_location`; tỉnh không có dữ liệu vẫn hiện với trạng thái missing.
- Màu AQI và màu nồng độ được tách về ý nghĩa; nồng độ vật lý không bị gán nhãn sức khỏe AQI.
- Bản đồ User/Admin hiện truyền `metric="aqi"`; pollutant được chọn chủ yếu điều khiển KPI, trend và ranking, không đổi lớp bản đồ sang nồng độ pollutant.

### Thời gian và biểu đồ

| Loại | Cách dùng |
| --- | --- |
| Trend line SVG | Chuỗi giờ/ngày/tháng; break line khi thiếu slot |
| Horizontal bar SVG | Top tỉnh, sector và subsector |
| Calendar heatmap | AQI ngày của một tỉnh, tối đa 12 tháng |
| Emission trend SVG | Native quantity theo tháng/năm |
| Bảng | Observation, priority areas, source emissions; hỗ trợ CSV ở một số view |

Giờ trao đổi qua API là UTC có offset; UI hiển thị UTC+7. Ngày/tháng dùng lịch `Asia/Ho_Chi_Minh`. Hourly mặc định lấy tối đa 7 ngày gần nhất nếu không truyền khoảng; daily/monthly tối đa khoảng một năm trong projection mặc định. Monthly concentration là trung bình có trọng số số mẫu; không tạo AQI tháng bằng trung bình AQI ngày.

## 4.4.1. Luồng yêu cầu từ giao diện đến Data Lakehouse

```mermaid
sequenceDiagram
    actor User
    participant UI as React Dashboard
    participant Vite as Vite/reverse proxy
    participant API as FastAPI
    participant Repo as Gold Repository
    participant Trino
    participant Gold as Iceberg Gold/MinIO

    User->>UI: Chọn tỉnh, chỉ số, độ phân giải, thời gian
    UI->>UI: temporalQuery() tạo URLSearchParams
    UI->>Vite: GET /api/dashboard?... 
    Vite->>API: Proxy request
    API->>Repo: DashboardQuery đã validate
    Repo->>Trino: Resolve timeline/publication
    Trino->>Gold: Đọc pointer/manifest
    Gold-->>Trino: Snapshot mapping
    Repo->>Trino: SELECT ... FOR VERSION AS OF snapshot
    Trino->>Gold: Đọc mart/dimension đã pin
    Gold-->>Trino: Rows
    Trino-->>Repo: JSON pages
    Repo->>Repo: Kiểm tra source/lane, pivot và metadata
    Repo-->>API: Pydantic model
    API-->>UI: JSON camelCase + gzip
    UI->>UI: View model, KPI, map, chart, table
    UI-->>User: Dashboard cập nhật
```

Frontend có timeout 30 giây cho hourly và 120 giây cho daily/monthly; request cũ bị hủy khi bộ lọc thay đổi. Cache được xóa nếu `metadata.generation` (timeline) đổi.

## 4.4.2. Bộ lọc, truy vấn và tổng hợp dữ liệu

### Bộ lọc giao diện

- Độ phân giải: `hourly`, `3h`, `daily`, `monthly`; Backend quy `3h` về đọc mart hourly nhưng giữ cách trình bày/cadence.
- Khu vực: toàn quốc hoặc `provinceCode` cho phép lọc view phía Frontend; một số API chi tiết truyền `admin_code` xuống Backend.
- Chỉ số: AQI, PM2.5, PM10, PM1, NO₂, SO₂, CO, O₃; Admin có thêm AOD/tổng cột và khí tượng nếu metadata công bố.
- Thời gian: năm, tháng, khoảng ngày/giờ, preset 1 giờ/24 giờ/48 giờ/7 ngày.
- Semantic filters: `source`, `series_id`, `method_version`, `applicability_profile`, `compatibility_id`, `timeline_id`; thường được giữ trong URL để tái lập cùng lane.
- Phát thải: pollutant, month/year, year, sector/subsector, source type, search và pagination.

### Quy tắc truyền và xử lý

`temporalQuery()` tạo query string với `resolution`, `start`, `end` cùng semantic filters. Dashboard dùng end inclusive ở mức giao diện; repository đổi thành khoảng half-open khi đọc Gold. API Gold history dùng end exclusive và daily/monthly yêu cầu mốc khớp nửa đêm Việt Nam.

Backend phân nhóm theo `release_id × series_id × location × time × pollutant`; daily/monthly đọc mart materialized. Frontend nhóm trend theo mốc thời gian, tính trung bình có trọng số `metricSampleCounts`, ranking giảm dần và chỉ hiển thị AQI cho một observation tương thích thay vì lấy trung bình AQI.

## 4.4.3. Kiểm soát truy cập và phân quyền

### Trạng thái hiện tại

Ứng dụng **chưa triển khai xác thực và phân quyền**:

- Không có JWT, cookie session, OAuth hay Supabase Auth trong Backend/Frontend.
- Không có dependency/middleware lấy current user hoặc kiểm tra role.
- `/admin` và `/admin/emissions` chỉ được phân biệt bằng client-side path.
- `/api/admin/dashboard` và `/api/admin/emissions/*` không yêu cầu credential.
- `App.tsx` chọn component trực tiếp theo `window.location.pathname`; không có protected route.
- `GOLD_TRINO_USER=gold_api` chỉ là identity gửi sang Trino, không đại diện người dùng ứng dụng và không được ánh xạ role.
- Airflow có tài khoản Admin riêng cho giao diện Airflow; cơ chế này không bảo vệ dashboard.

Vì vậy chưa thể viết rằng “User/Admin đã được phân quyền”. Cách diễn đạt đúng là hệ thống **đã tách giao diện và namespace API theo chức năng nhưng chưa thực thi access control**.

### Thiết kế cần bổ sung trước khi triển khai công khai

1. Chọn nhà cung cấp identity (JWT/OIDC hoặc Supabase Auth) và xác minh token tại FastAPI.
2. Tạo dependency `get_current_user` và `require_admin`; áp dụng cho toàn bộ `/api/admin/*`.
3. Bảo vệ route Admin ở Frontend để cải thiện UX, nhưng xem Backend là điểm thực thi quyền bắt buộc.
4. Xác định User dashboard là public hay yêu cầu đăng nhập; ghi rõ policy.
5. Cấu hình CORS/reverse proxy, rate limit, audit log và principle of least privilege cho Trino.
6. Viết test 401/403 và test không thể gọi trực tiếp Admin API bằng tài khoản User.

## Mô hình dữ liệu Gold phục vụ phân tích

### Nhóm bảng vật lý đã có DDL/job/repository

| Nhóm | Bảng tiêu biểu | Grain/vai trò |
| --- | --- | --- |
| Dimension | `dim_admin_unit`, `dim_geo_component`, `dim_location` | release × đơn vị/geometry/location |
| Series/metric/time | `dim_air_quality_series`, `dim_metric`, `dim_date`, `dim_hour` | Ngữ nghĩa nguồn, unit, thời gian |
| AQI metadata | `dim_aqi_method`, `ref_aqi_breakpoint` | Method version và breakpoint |
| Concentration fact | `fact_air_quality_hourly` | release × series × hour × metric |
| AQI fact | `fact_aqi_pollutant_hourly/daily`, `fact_aqi_hourly/daily` | sub-index/overall theo method |
| Serving marts | `mart_air_quality_hourly/daily/monthly` | release × series × thời gian × pollutant |
| Quality | `mart_source_quality_daily` | expected/valid/missing/invalid theo ngày |
| Môi trường | `fact_environmental_hourly`, `mart_environmental_daily/monthly` | location/series × time × metric |
| Model AQI | `fact_air_quality_hourly_estimated`, `fact_model_aqi_hourly/daily` | AQI mô hình CAMS sáu chất |
| Native WAQI | `fact_waqi_station_daily_native` | station × date × variable |
| Native emissions | `fact_emission_aggregate_native`, `fact_emission_source_native`, `mart_emission_country_period_native` | period/hierarchy hoặc source |
| Publication | `gold_release`, `gold_current_release`, `gold_timeline`, `gold_timeline_current`, `gold_serving_manifest` | Pin snapshot và scope công bố |
| Lineage | `fact_measurement_provenance` | Nguồn, clock và interval của phép đo |

DDL thực thi nằm ở `lakehouse/gold/gold.sql`; mô tả cột/grain ở `lakehouse/gold/SCHEMA.md`; job tạo dữ liệu ở `spark/jobs/gold/`. Đây là implementation, không chỉ ERD dự kiến. Tuy nhiên việc bảng có DDL/code không chứng minh môi trường đang có đủ publication/dữ liệu tại thời điểm rà soát.

### KPI và công thức quan trọng

- Nồng độ ngày/tháng: `sum(concentration_sum) / sum(valid_hours)`; không lấy trung bình lồng nhau.
- Độ phủ: số mẫu hợp lệ/kỳ vọng; tách absent, missing value và invalid.
- Xếp hạng tỉnh: trung bình metric theo kỳ, có trọng số số mẫu hợp lệ.
- YoY PM2.5: so các cặp tỉnh–calendar slot tồn tại ở cả hai kỳ; ngày 29/2 không tái dùng 28/2.
- AQI: dùng kết quả đã materialize theo method; không trung bình AQI để tạo chỉ số toàn quốc/tháng.
- Priority trend dự kiến: tăng mạnh `>= 8%`, tăng nhẹ `> 2%`, giảm `<= -2%`, còn lại ổn định.
- Phát thải: giữ `quantity_native`; chỉ so trong cùng pollutant/unit/scope, không tự quy đổi.

## Đối chiếu năm nhóm tài liệu được yêu cầu

### A. Kiến trúc và luồng cung cấp dữ liệu

Các file trọng tâm: `docker-compose.yml`, `spark/config/spark-defaults.conf`, `docker/trino/etc/catalog/iceberg.properties`, `airflow/dags/`, `docs/dashboard/data-processing.md`, `docs/lakehouse/GOLD.md`.

### B. Source code Backend

Các file trọng tâm: `backend/app/main.py`, `backend/app/api/routes/`, `backend/app/core/config.py`, `backend/app/repositories/factory.py`, `backend/app/repositories/gold/`, `backend/app/services/`, `backend/app/schemas/`.

Kết luận mock/real: runtime lấy dữ liệu thật từ Gold qua Trino; không fallback mock/sample.

### C. Source code và giao diện Frontend

Các file trọng tâm: `frontend/src/App.tsx`, `frontend/src/pages/`, `frontend/src/features/dashboard/`, `frontend/src/features/geography/`, `frontend/src/features/analytics/`, `frontend/src/features/emissions/`, `frontend/package.json`.

Thư viện chính: React 19, TypeScript, Vite, Tailwind CSS 4, Leaflet/react-leaflet. Biểu đồ không dùng Chart.js/ECharts; code tự dựng SVG.

### D. Mô hình dữ liệu phục vụ phân tích

Các file trọng tâm: `lakehouse/gold/gold.sql`, `lakehouse/gold/SCHEMA.md`, `docs/diagrams/gold/*.dbml`, `spark/jobs/gold/marts.py`, `spark/jobs/gold/publication.py` và các repository Gold.

Phân biệt trạng thái: schema/job/mart đã được cài đặt trong code; dữ liệu publication cụ thể chưa được xác minh ở runtime trong lần rà soát này. Priority Areas/annual summary chưa được repository dashboard Gold cấp dữ liệu.

### E. Xác thực và phân quyền

Không có cơ chế auth của ứng dụng. Supabase trong repository là nguồn thu thập dữ liệu, không phải Supabase Auth. User không cần đăng nhập; Admin cũng chưa bị kiểm tra quyền ở Frontend hoặc Backend.

## Giới hạn xác minh và việc cần làm để hoàn thiện báo cáo

- `docker compose ps` không chạy được do môi trường rà soát không có quyền Docker socket; vì vậy chưa xác nhận trạng thái container, publication hiện hành hoặc số liệu thực tế.
- Không có ảnh PNG/JPG dashboard trong repository và chưa chụp được UI runtime.
- Có thể xác minh tĩnh bằng build/test source; xác minh tích hợp cần chạy MinIO, Nessie, Trino, publication Gold, FastAPI và Vite.
- Trước khi nộp báo cáo nên bổ sung hai ảnh dashboard thật, kết quả `GET /api/gold/history/catalog`, một response `/api/dashboard`, và ảnh/tab Priority Areas chỉ khi API đã thực sự trả dữ liệu.

## Tài liệu và source tham chiếu

- Kiến trúc hạ tầng: `docker-compose.yml`
- Catalog/storage: `docker/trino/etc/catalog/iceberg.properties`, `spark/config/spark-defaults.conf`
- Pipeline: `airflow/dags/`, `spark/jobs/silver/`, `spark/jobs/gold/`
- Gold schema: `lakehouse/gold/SCHEMA.md`, `lakehouse/gold/gold.sql`
- Backend: `backend/app/main.py`, `backend/app/api/routes/`, `backend/app/repositories/gold/`
- Frontend: `frontend/src/App.tsx`, `frontend/src/pages/`, `frontend/src/features/`
- Tài liệu dashboard: `docs/dashboard/data-processing.md`, `docs/dashboard/run-dashboard.md`

