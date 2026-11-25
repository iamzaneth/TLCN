# Dashboard

React, TypeScript, Vite, Leaflet. Hướng dẫn cài/chạy FE–BE: [Chạy dashboard](../docs/RUN_DASHBOARD.md).

Từ repo root: `npm --prefix frontend ci`, rồi `npm --prefix frontend run dev`.
Proxy `/api` tới backend qua `API_PROXY_TARGET` (mặc định `http://127.0.0.1:8000`).
Production build: `npm --prefix frontend run build`; output `frontend/dist/app`.
Frontend đọc metadata/đơn vị từ API, không tính lại AQI hoặc thay dữ liệu thiếu bằng 0.

Chatbot nổi sau đăng nhập: [cấu hình backend và giới hạn](../docs/CHATBOT.md).
