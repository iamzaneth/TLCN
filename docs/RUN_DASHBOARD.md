# Chạy dashboard

Dashboard gồm React/TypeScript/Vite trên host và FastAPI trên host. Historical
đọc publication qua Trino; Live đọc Supabase độc lập. Nếu chưa có lakehouse và
publication, làm theo [RUN_FROM_SCRATCH.md](RUN_FROM_SCRATCH.md) trước.

## 1. Cài dependency và cấu hình

Chạy từ thư mục gốc repo; dùng lại venv/dependency nếu đã cài:

```bash
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

Backend đọc `.env` ở gốc repo; biến môi trường của process được ưu tiên.
Có thể đặt `TLCN_ENV_FILE` để chọn file khác.

| Nhu cầu | Cấu hình backend |
| --- | --- |
| Historical | `GOLD_TRINO_URI=http://127.0.0.1:8083` và publication hợp lệ |
| Live | `LIVE_DATABASE_URL`, `LIVE_SUPABASE_URL`, `LIVE_SUPABASE_SERVICE_KEY`, `LIVE_STORAGE_BUCKET` |
| Xác thực | `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` |

Các tùy chọn đầy đủ ở [backend/.env.live.example](../backend/.env.live.example).
Trino phải đang chạy; có thể khởi động lại stack đã bootstrap:

```bash
docker compose up -d --wait
```

Để đăng nhập và nhận realtime trực tiếp từ Supabase, tạo `frontend/.env.local`:

```dotenv
VITE_SUPABASE_URL=https://PROJECT_REF.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=YOUR_BROWSER_SAFE_PUBLISHABLE_OR_ANON_KEY
```

Các biến `VITE_*` được nhúng vào frontend. Chỉ dùng key publishable/anon tại
đây; giữ service key/DB password trong backend. Khởi động lại Vite sau khi đổi
file env; build lại nếu dùng bản build.

## 2. Chạy backend và frontend

Terminal thứ nhất, từ repo root:

```bash
backend/.venv/bin/python scripts/serve_api.py --host 127.0.0.1 --port 8000
```

Terminal thứ hai, từ repo root:

```bash
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Mở **http://127.0.0.1:5173**. Vite chuyển `/api` tới
`http://127.0.0.1:8000`. Nếu backend dùng địa chỉ khác:

```bash
API_PROXY_TARGET=http://127.0.0.1:8010 \
  npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

| Đường dẫn | Chức năng |
| --- | --- |
| `/` | Dashboard người dùng, chọn Live/Historical |
| `/login` | Đăng nhập Supabase |
| `/expert`, `/expert/history` | Không gian chuyên gia, cần role phù hợp |
| `/admin`, `/admin/operations`, `/admin/emissions` | Quản trị, cần role admin |
| Backend `/docs` | Swagger API, ví dụ http://127.0.0.1:8000/docs |

## 3. Kiểm tra kết nối

```bash
curl -fsS http://127.0.0.1:8000/api/health
curl -fsS http://127.0.0.1:5173/api/health
curl -fsS http://127.0.0.1:8000/api/history/catalog
```

Hai health endpoint phải trả `{"status":"ok"}`. Health chỉ xác nhận API và
proxy đang chạy; catalog mới kiểm đường Historical tới publication.

| Hiện tượng | Kiểm tra |
| --- | --- |
| Trang không mở | Process Vite, log terminal và cổng 5173 có đang được dùng |
| `/api` lỗi proxy | Backend cổng 8000 và `API_PROXY_TARGET` |
| `history_not_initialized` | Chưa có publication activate; chạy DAG theo hướng dẫn từ đầu |
| Historical lỗi Trino/pin | `GOLD_TRINO_URI`, service Trino và snapshot của publication |
| Live unavailable | Biến `LIVE_*`, DB/Storage Supabase và finalized collection runs |
| Đăng nhập chưa khả dụng / 401 / 403 | Biến Auth backend/frontend, phiên đăng nhập và role tài khoản |

## 4. Build và xem bản build local

```bash
npm --prefix frontend run build
npm --prefix frontend run preview -- --host 127.0.0.1 --port 4173 --strictPort
```

Output là `frontend/dist/app/`, preview tại http://127.0.0.1:4173. Preview cũng
dùng proxy `/api` và vẫn cần backend; lệnh preview dùng để xem bản build local.
Kiểm tra mã frontend bằng `npm --prefix frontend run lint` và build ở trên.

Backend tự lưu projection Live đã xác minh tại `.local/live-cache/snapshot.json`.
Đặt thư mục này trên volume bền khi triển khai; file chỉ chứa projection đã làm
sạch, có kiểm tra identity/checksum và giới hạn tuổi restore mặc định 24 giờ.
`LIVE_CACHE_PATH=` tắt persistence; `LIVE_CACHE_MAX_AGE_SECONDS` đổi giới hạn tuổi.
Mỗi worker độc lập cần đường cache riêng. Các giá trị freshness của nguồn vẫn
được tính từ thời điểm quan trắc/thu thập, không được thay bằng thời điểm restore.

`/api/health` là liveness. Dùng `/api/health/ready?mode=history` hoặc `mode=live`
để kiểm tra readiness tương ứng; `mode=all` kiểm cả Historical và Live được cấu
hình. Live có thể phục vụ provider đã sẵn sàng trong khi provider khác đang tải.

Dừng frontend/backend bằng `Ctrl+C` trong terminal tương ứng.
Xem thêm [dữ liệu](DATA.md), [schema](LAKEHOUSE_SCHEMA.md) và [pipeline](PIPELINE.md).
