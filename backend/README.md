# Air Quality API

FastAPI phục vụ historical publication qua Trino và Auth/Live qua Supabase.

Cài đặt, cấu hình và khởi động: [Chạy từ đầu](../docs/RUN_FROM_SCRATCH.md).

Chạy từ repo root: `backend/.venv/bin/python scripts/serve_api.py --port 8000`.
Historical reads dùng snapshot pins; dữ liệu thiếu giữ NULL.

Gemini chatbot: [cấu hình UV, endpoint và kiểm thử](../docs/CHATBOT.md).
