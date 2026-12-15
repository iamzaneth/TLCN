# AQ Lakehouse — Nền tảng phân tích chất lượng không khí Việt Nam

AQ Lakehouse là hệ thống thu thập, lưu trữ, xử lý và trực quan hóa dữ liệu chất lượng không khí tại Việt Nam. Dự án kết hợp dữ liệu mô hình khí quyển, dữ liệu quan trắc từ các nhà cung cấp và kiểm kê phát thải để hỗ trợ theo dõi hiện trạng, tra cứu lịch sử và phân tích theo không gian, thời gian.

Hệ thống tổ chức dữ liệu lịch sử theo kiến trúc Lakehouse Bronze–Silver–Gold, đồng thời cung cấp luồng Live từ Supabase. Người dùng truy cập dữ liệu qua dashboard bản đồ, biểu đồ và API; các chức năng chuyên sâu được phân quyền theo ba vai trò **User, Expert và Admin**.

## Tính năng chính

- **Theo dõi chất lượng không khí:** bản đồ tỉnh/thành và điểm quan trắc, AQI, thông số ô nhiễm, trạng thái nguồn và độ mới của dữ liệu; cập nhật Live qua Supabase Realtime và SSE.
- **Tra cứu dữ liệu lịch sử:** lọc theo nguồn, địa phương, chỉ số và khoảng thời gian; xem diễn biến trên bản đồ, biểu đồ và bảng dữ liệu theo các độ phân giải được nguồn hỗ trợ.
- **Phân tích chuyên sâu:** so sánh địa phương và chỉ số, thống kê mô tả, xu hướng, mùa vụ, tương quan và độ phủ dữ liệu CAMS trong không gian Expert.
- **Phân tích phát thải:** khai thác kiểm kê Climate TRACE theo khí, thời kỳ, ngành và nguồn phát thải.
- **Đánh giá chỉ báo vượt ngưỡng:** tra cứu ngưỡng QCVN và các kết quả đánh giá kèm điều kiện về đơn vị, cửa sổ thời gian, độ phủ và tính phù hợp của dữ liệu.
- **Quản trị và phân quyền:** xác thực bằng Supabase Auth, kiểm soát quyền truy cập phía API, dashboard Admin cho tổng quan, phát thải và trạng thái vận hành.
- **Trợ lý AI:** chatbot Gemini hỗ trợ hỏi đáp và khai thác dữ liệu qua các công cụ được cấp theo vai trò của tài khoản đã đăng nhập.
- **Xử lý và công bố dữ liệu:** điều phối bằng Airflow, hỗ trợ cập nhật incremental và công bố bộ snapshot nhất quán, giữ phiên dữ liệu trước để rollback.

## Kiến trúc hệ thống

```mermaid
flowchart TB
    landing["Landing: CAMS, WAQI CSV, Climate TRACE, dữ liệu địa lý"]
    cloud["Supabase: finalized API runs và raw objects"]

    subgraph historical["Luồng lịch sử — Airflow + Spark"]
        bronze["Bronze: dữ liệu nguồn và provenance"]
        silver["Silver: chuẩn hóa, kiểm tra chất lượng"]
        gold["Gold: dimensions, facts và tổng hợp phân tích"]
        publication["Publication: bộ snapshot đã xác minh"]
        bronze --> silver --> gold --> publication
    end

    landing --> bronze
    cloud --> bronze
    storage["MinIO + Apache Iceberg + Nessie"] --- bronze
    storage --- silver
    storage --- gold
    publication --> trino["Trino: truy vấn lịch sử"]
    trino --> api["FastAPI: API, phân quyền và phân tích"]
    cloud --> live["Live service: xác minh và cache dữ liệu"]
    live --> api
    auth["Supabase Auth"] --> api
    api --> ui["React Dashboard: User / Expert / Admin"]
    auth --> ui
    api <--> gemini["Gemini: chatbot và function calling"]
```

### Các lớp dữ liệu

| Thành phần | Vai trò |
| --- | --- |
| **Landing** | Tiếp nhận tệp nguồn bên ngoài; dữ liệu API được lấy từ finalized runs và Storage trên Supabase. |
| **Bronze** | Lưu dữ liệu nguồn cùng thông tin định danh, checksum và dấu vết phục vụ kiểm chứng. |
| **Silver** | Chuẩn hóa cấu trúc, thời gian, địa lý, đơn vị và chất lượng; giữ sự khác biệt giữa nguồn và phương pháp. |
| **Gold** | Mô hình dimensions/facts phục vụ AQI, chất ô nhiễm, khí tượng, phát thải và chất lượng dữ liệu. |
| **Publication** | Ghim một bộ snapshot Silver/Gold nhất quán để API lịch sử đọc; hỗ trợ khôi phục phiên công bố trước. |
| **API và Dashboard** | Truy vấn lịch sử qua Trino, phục vụ Live từ Supabase và hiển thị theo quyền của người dùng. |

MinIO cung cấp object storage tương thích S3, Apache Iceberg quản lý bảng và snapshot, Nessie quản lý catalog. Các bảng chuẩn hóa và phân tích chính sử dụng namespace `aq_silver` và `aq_gold`.

### Điều phối pipeline

Hệ thống có hai DAG lịch sử:

- **`landing_batch_to_gold`:** chạy thủ công để xử lý các nguồn Landing qua Bronze → Silver → Gold, xác minh và công bố dữ liệu.
- **`supabase_daily_to_gold`:** nạp các lượt thu thập API đã finalized từ Supabase, xử lý và công bố dữ liệu; lịch chạy **00:30 theo múi giờ Asia/Ho_Chi_Minh**, có catchup theo cấu hình.

Luồng Live phục vụ độc lập với publication lịch sử. Daily DAG lấy dữ liệu đã thu thập, không trực tiếp bật collector gọi WAQI/Ninjas.

## Nguồn dữ liệu

| Nguồn | Nội dung | Vai trò trong hệ thống |
| --- | --- | --- |
| **CAMS EAC4** | Dữ liệu tái phân tích khí quyển dạng GRIB: bụi, khí ô nhiễm, nhiệt độ, áp suất, độ ẩm và các thành phần gió. Bộ nguồn dự án bao gồm các năm 2003–2025. | Phân tích lịch sử và tổng hợp theo địa phương, tính AQI mô hình và các chỉ số môi trường. |
| **WAQI Historical** | Tệp CSV lịch sử theo trạm/ngày, gồm các chỉ số do nguồn cung cấp. | Tra cứu dữ liệu lịch sử theo trạm; overall AQI chỉ có khi nguồn thực sự cung cấp. |
| **WAQI API** | AQI tổng thể, chỉ số thành phần và dữ liệu thời tiết native theo trạm. | Theo dõi Live và nạp lịch sử qua finalized collection runs trên Supabase. |
| **API Ninjas** | AQI tổng thể, chỉ số thành phần và nồng độ native tại các điểm truy vấn. | Theo dõi Live và lưu lịch sử theo slot thu thập; mức sẵn có phụ thuộc dịch vụ và gói API. |
| **Climate TRACE** | Kiểm kê phát thải theo khí, kỳ báo cáo, ngành, phân ngành và nguồn/cơ sở. | Phân tích phát thải; giữ riêng các cấp tổng hợp để tránh cộng trùng. |
| **Dữ liệu hành chính và địa lý Việt Nam** | Mã, tên, phân cấp hành chính và geometry/GeoJSON ranh giới. | Ánh xạ địa phương, tổng hợp không gian và hiển thị bản đồ. |

Dữ liệu mô hình, quan trắc, AQI tổng thể, IAQI từng chất và nồng độ vật lý được giữ rõ nguồn gốc và ý nghĩa. Dữ liệu thiếu không được coi là 0; kết quả đối chiếu ngưỡng cần đủ bằng chứng về đơn vị và thời gian. Chỉ báo từ mô hình không thay thế kết luận tuân thủ pháp quy từ quan trắc được chứng nhận.

Khoảng dữ liệu nguồn có sẵn không đồng nghĩa với khoảng đã xử lý và công bố. Phạm vi thực tế đang phục vụ được xác định qua catalog/publication của hệ thống.

## Công nghệ sử dụng

| Nhóm | Công nghệ | Mục đích |
| --- | --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS | Dashboard, giao diện phân quyền và công cụ phân tích. |
| Bản đồ | Leaflet, React Leaflet, GeoJSON | Hiển thị ranh giới, điểm quan trắc và lớp dữ liệu không gian. |
| Backend | Python, FastAPI, Pydantic, Uvicorn | API, validation, xác thực và dịch vụ phân tích. |
| Xử lý dữ liệu | Apache Spark, PyArrow, ecCodes, NumPy, Shapely, PyProj | ETL, đọc GRIB, chuyển đổi vật lý và xử lý không gian. |
| Lakehouse | Apache Iceberg, MinIO, Project Nessie | Lưu trữ bảng, object storage, catalog và snapshot. |
| Truy vấn | Trino | Truy vấn SQL phục vụ dữ liệu lịch sử. |
| Điều phối | Apache Airflow, DockerOperator | Lập lịch, điều phối và kiểm soát pipeline. |
| Auth và Live | Supabase Auth, PostgreSQL, Storage, Realtime, SSE | Xác thực, lưu trữ nguồn API và cập nhật dữ liệu Live. |
| Trợ lý AI | Google Gemini, Google Gen AI SDK | Hỏi đáp và gọi công cụ khai thác dữ liệu theo quyền. |
| Triển khai local | Docker, Docker Compose | Chạy các dịch vụ hạ tầng và môi trường xử lý. |
| Kiểm thử | pytest, Node.js Test Runner, Playwright, ESLint, TypeScript | Kiểm thử backend/frontend, tương tác trình duyệt và kiểm tra mã nguồn. |

## Cấu trúc thư mục

```text
.
├── airflow/dags/       # Hai DAG và logic điều phối
├── backend/            # FastAPI, repository, service và kiểm thử
├── frontend/           # Dashboard React/TypeScript
├── spark/              # Job Bronze, Silver, Lakehouse và cấu hình Spark
├── docker/             # Image và cấu hình hạ tầng
├── supabase/           # Migration và công cụ vận hành Supabase
├── scripts/            # Bootstrap, xác minh, migration và benchmark
├── data/               # Nguồn, staging và checkpoint local
├── docs/RUN_COMMANDS.md
└── docker-compose.yml
```

## Hướng dẫn chạy

Toàn bộ lệnh cài đặt, khởi động dịch vụ, nạp dữ liệu, chạy dashboard, kiểm thử, migration, benchmark và backup/reset được tập hợp trong **[RUN_COMMANDS.md](docs/RUN_COMMANDS.md)**.

Các tệp dữ liệu lớn và credential không được cung cấp trong Git. Khi chuẩn bị môi trường, cần cấu hình `.env`, nguồn Landing và quyền truy cập Supabase tương ứng. Giữ nguồn và checkpoint trong `data/checkpoints/` khi vận hành hoặc reset local.
