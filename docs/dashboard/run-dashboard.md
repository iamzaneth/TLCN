# Chạy backend và frontend

[Danh mục tài liệu](../README.md) · [Luồng dữ liệu dashboard](data-processing.md)

Dashboard đọc **Gold đã công bố qua Trino**. Backend chỉ đăng ký repository Gold;
Parquet/ETL trong `backend/app/` dùng cho nghiên cứu và test, không phải nguồn
runtime. Compose hiện không có service FastAPI hoặc frontend.

## 1. Chuẩn bị môi trường và dữ liệu

Cần Python 3.12, Node.js 24, npm và hạ tầng Lakehouse trong
[hướng dẫn vận hành](../operations/RUN.md). Các lệnh chạy từ repository root:

```bash
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci

docker compose config --quiet
docker compose up -d --build
docker compose ps -a
```

Cài FE/BE một lần; không tạo lại virtualenv mỗi lần mở web. Một stack mới chưa có
bảng hoặc publication: chạy pipeline trong [RUN.md](../operations/RUN.md#3-chạy-pipeline).
Không cần tạo Parquet hoặc chạy ETL GRIB riêng để mở dashboard Gold.

## 2. Chạy FastAPI

Terminal thứ nhất, từ repository root:

```bash
DASHBOARD_DATA_SOURCE=gold \
GOLD_TRINO_URI=http://127.0.0.1:8083 \
GOLD_TRINO_USER=gold_api GOLD_SCHEMA=gold GOLD_CHANNEL=air_quality \
PYTHONPATH=backend backend/.venv/bin/python -m uvicorn app.main:app \
  --host 127.0.0.1 --port 8000 --reload --timeout-graceful-shutdown 5
```

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `DASHBOARD_DATA_SOURCE` | `gold` | Nguồn runtime được hỗ trợ |
| `GOLD_TRINO_URI` | `http://127.0.0.1:8083` | Địa chỉ Trino nhìn từ tiến trình backend |
| `GOLD_TRINO_USER` | `gold_api` | User gửi truy vấn Trino |
| `GOLD_SCHEMA` | `gold` | Namespace Gold đã công bố |
| `GOLD_CHANNEL` | `air_quality` | Channel phục vụ dashboard |

Backend nạp `.env` ở repository root làm cấu hình mặc định; environment của tiến trình có ưu tiên cao hơn. `TLCN_ENV_FILE` chọn file khác, hoặc đặt rỗng để chỉ dùng environment.
Nếu đổi `TRINO_PORT`, cập nhật `GOLD_TRINO_URI` tương ứng. Nếu chạy backend trong
Docker network, URI dùng service name `http://trino:8080`.

Kiểm tra ở terminal khác:

```bash
curl -fsS http://127.0.0.1:8000/api/health
curl -fsS http://127.0.0.1:8000/api/gold/history/catalog
```

Health chỉ xác nhận API hoạt động. Catalog kiểm tra đường đọc publication Gold.
OpenAPI: [http://localhost:8000/docs](http://localhost:8000/docs).

## 3. Chạy frontend

Terminal thứ hai, từ repository root:

```bash
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Mở [http://localhost:5173/user](http://localhost:5173/user) hoặc
[http://localhost:5173/admin](http://localhost:5173/admin).
Trang tỉnh dùng `/user/province/01` hoặc `/admin/province/01`.

Vite dev và preview proxy `/api` đến `http://127.0.0.1:8000`. Frontend luôn dùng
Gold; không cần `VITE_DASHBOARD_SOURCE` hay `--mode gold`.

```bash
curl -fsS http://127.0.0.1:5173/api/health
```

## 4. Đổi cổng và cấu hình proxy

Nếu API dùng cổng 8011 và frontend dùng 5181:

```bash
# Terminal 1
PYTHONPATH=backend backend/.venv/bin/python -m uvicorn app.main:app \
  --host 127.0.0.1 --port 8011 --reload
```

```bash
# Terminal 2
API_PROXY_TARGET=http://127.0.0.1:8011 \
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5181 --strictPort
```

Có thể sao chép `frontend/.env.example` thành `frontend/.env.local` và sửa
`API_PROXY_TARGET` để lưu cấu hình; khởi động lại Vite sau khi đổi biến.

## 5. Build và xem bản build

Giữ backend đang chạy, sau đó:

```bash
npm --prefix frontend run build
API_PROXY_TARGET=http://127.0.0.1:8000 \
npm --prefix frontend run preview -- --host 127.0.0.1 --port 4173 --strictPort
```

Output nằm trong `frontend/dist/app/`. Preview dùng để kiểm tra bản build cục bộ.
Khi triển khai trên web server, cấu hình SPA rewrite về `index.html` cho các route
User/Admin/tỉnh và reverse proxy `/api/*` đến FastAPI, giữ nguyên tiền tố `/api`.

## 6. Lỗi thường gặp

| Hiện tượng | Kiểm tra |
| --- | --- |
| `No module named app` | Chạy ở repository root và đặt `PYTHONPATH=backend` |
| `ERR_CONNECTION_REFUSED` ở `/api` | Backend đang chạy và `API_PROXY_TARGET` đúng cổng |
| `/api/health` trả 200, dữ liệu trả 503 | Kiểm tra Trino, `GOLD_SCHEMA`, channel và Gold publication |
| Catalog chưa có timeline | Nạp Silver rồi publish Gold; xem RUN và Gold runbook |
| AQI NULL nhưng có nồng độ | Xem method, trạng thái và missing reason; CAMS instantaneous không đủ điều kiện VN_AQI tham chiếu |
| Khoảng ngày trả 422 | Kiểm tra giới hạn truy vấn, timezone và compatibility/series filters |
| Dữ liệu không đổi sau cập nhật backend | Restart API nếu chạy không có `--reload` |
| Cổng frontend đã bị chiếm | Dừng tiến trình cũ hoặc chọn cổng khác; `--strictPort` giúp phát hiện rõ |

Thiếu dữ liệu giữ NULL; API không chuyển sang sample khi Gold lỗi. Kiểm tra
`gold_current_release`, `gold_timeline_current` và snapshot manifest theo
[Gold runbook](../../lakehouse/gold/RUNBOOK.md).

Dừng FE/BE bằng `Ctrl+C`; dừng hạ tầng bằng `docker compose down` để giữ dữ liệu.

Live và thông báo Supabase dùng cấu hình riêng; xem [hướng dẫn Live](live-monitoring.md). Máy phát triển hiện dùng frontend :5173, proxy API :8011, và notification relay cùng origin.
