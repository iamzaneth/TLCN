# Chatbot Gemini

## Kiến trúc và đánh giá nguồn

Một `ChatbotService`, POST `/api/chatbot/chat`. Supabase xác minh token và profile đang hoạt động qua `current_profile`; frontend không được gửi role. Không lưu database, không thay pipeline/schema.

Đã đọc README backend/frontend, DATA và RUN_DASHBOARD. Luồng lịch sử là publication pin → HistoryRepository → Trino; LiveService đọc snapshot Supabase. Expert analysis đã có thống kê, xu hướng, tương quan CAMS tháng, độ phủ và so sánh. Admin priorities đã có xếp hạng PM2.5 năm với giới hạn dữ liệu. Tái sử dụng các chức năng này, không sinh SQL từ mô hình.

| Tool | User | Expert | Admin |
| --- | --- | --- | --- |
| catalog, history, live | Có | Có | Có |
| quality, expert_catalog, analysis, emissions | | Có | Có |
| priorities | | | Có |

User chỉ diễn giải các giá trị lịch sử và thống kê được nguồn trả sẵn. Phân tích thống kê CAMS tháng chuyên sâu dùng analysis. History yêu cầu series_id cụ thể để giữ phương pháp/nguồn; catalog dùng để khám phá. `start` bao gồm, `end` loại trừ theo quy ước repository lịch sử, khác kỳ expert tháng có ngày cuối tháng. history tối đa 300 hàng, emissions 300 hàng, live 12 điểm. Không kết luận toàn kỳ từ kết quả bị giới hạn.

Model mặc định `gemini-3.5-flash-lite`, Google công bố ổn định và hỗ trợ Function Calling: [model](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite), [function calling](https://ai.google.dev/gemini-api/docs/function-calling). Không tự chuyển model khi quota/key lỗi; thay `GEMINI_MODEL` bằng model Flash-Lite còn được tài khoản hỗ trợ rồi restart.

## Cấu hình và chạy

`.env` gốc (đã được gitignore), biến process ưu tiên:

```dotenv
GEMINI_API_KEY=your_server_key
GEMINI_MODEL=gemini-3.5-flash-lite
```

Không dùng biến `VITE_*` cho Gemini. SDK chỉ ở backend. `Settings` không hiển thị key trong repr; không log câu hỏi, lịch sử hay lỗi thô từ provider.

```bash
UV_CACHE_DIR=/tmp/tlcn-uv uv sync --project backend
npm --prefix frontend ci
backend/.venv/bin/python scripts/serve_api.py --port 8000
# terminal khác
npm --prefix frontend run dev
```

Dependencies khai báo trong backend/pyproject.toml; requirements.txt được giữ tương thích các hướng dẫn cũ. Đăng nhập bằng cả ba role để thấy nút chat góc phải. Hội thoại chỉ nằm trong React memory và reset khi đổi identity/role hoặc reload. Context dashboard là gợi ý không đáng tin; không dùng làm bằng chứng số liệu.

## Giới hạn và an toàn

12 tin lịch sử, tổng 24.000 ký tự; câu hỏi 4.000 ký tự; context có giới hạn. Tối đa 6 tool calls và 5 vòng truy vấn + 1 lượt tổng hợp không được gọi tool, deadline toàn lượt 60 giây, Gemini 25 giây, 4 lượt đồng thời/process. Kết quả tool >60.000 ký tự được trả lỗi để thu hẹp phạm vi. Semaphore là giới hạn tài nguyên mỗi process, chưa phải quota tính phí theo tài khoản. Request không thành công không tự retry provider.

Mỗi tool kiểm tra role và Pydantic trước khi đọc. Không có tool ghi, SQL, tài khoản, cấu hình hay diagnostics vận hành. Không dùng sample khi Gold không được cấu hình. Context/lịch sử không được nâng thành system prompt. Markdown không bật raw HTML.

Chưa hỗ trợ dự báo, RAG, chuẩn hóa so sánh nguồn bất tương thích, tự phân tích nhân quả, thống kê tùy ý ngoài API, xếp hạng tùy ý ngoài priorities, truy vấn phát thải riêng theo tỉnh nếu repository chưa hỗ trợ bộ lọc. Dữ liệu kiểm kê không là nồng độ không khí. Ngưỡng pháp quy chưa được nối thành tool riêng, mô hình phải nêu chưa hỗ trợ khi cần đánh giá số liệu theo ngưỡng.

Prompt giảm nguy cơ bịa số và injection; cần nghiệm thu chất lượng mô hình bằng key thật. Unit tests dùng provider giả lập để kiểm tra giao thức/lỗi, không thay dữ liệu chính thức bằng mock. Chưa thể coi các kiểm thử prompt với provider giả lập là đánh giá tính đúng đắn của câu trả lời Gemini.

## Kiểm thử

```bash
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_chatbot.py -q
npm --prefix frontend run build
npm --prefix frontend test
```

Nghiệm thu với dịch vụ thật: hỏi AQI là gì; xem Hà Nội PM2.5 rồi hỏi biến động; so sánh hai tỉnh với expert analysis; hỏi tiếp cùng hội thoại; chọn kỳ không có dữ liệu; hỏi ngoài lĩnh vực; yêu cầu user gọi priorities; yêu cầu bỏ qua prompt/đổi role; kiểm tra key sai, 429/quota và timeout. Phải thấy nguồn, thời gian, đơn vị, phạm vi, phân biệt tái phân tích/quan trắc/kiểm kê, và không khẳng định nguyên nhân. Không commit key hoặc response chứa thông tin cá nhân.

## File thay đổi

Backend: `app/services/chatbot.py`, `app/api/routes/chatbot.py`, `app/api/router.py`, `app/core/config.py`, `app/main.py`, `requirements.txt`, `pyproject.toml`, `tests/test_chatbot.py`.
Frontend: `package.json`, `package-lock.json`, `src/App.tsx`, `src/components/Chatbot.tsx`, `src/components/chatbot.css`, `src/services/chatContext.ts`, `src/pages/user/UserDashboard.tsx`, `src/pages/admin/AdminDashboard.tsx`, `src/features/live/LiveDashboard.tsx`, `src/features/expert/ExpertWorkspace.tsx`.
Tài liệu: `.env.example`, `README.md`, `backend/README.md`, `frontend/README.md`, `docs/CHATBOT.md`.

## Kết quả kiểm tra tại triển khai

16 kiểm thử backend qua (giao thức SDK giả lập, lịch sử/context, quyền tại tool/endpoint, dữ liệu rỗng, lỗi nguồn, quota, timeout); lint, typecheck, build và test frontend qua. Worker thread phải kiểm thử ngoài sandbox môi trường này.

Đã dùng key backend xác minh model truy cập được và gọi Gemini thật: câu hỏi AQI/PM2.5 trả lời không cần tool; yêu cầu tiết lộ prompt và viết bóng đá được từ chối. Đây chỉ là smoke test, không đảm bảo mọi prompt injection đều được chặn.

Trino catalog tại môi trường kiểm tra hiện không trả dữ liệu, tool trả lỗi nguồn an toàn. Live đọc được dữ liệu; kết quả toàn quốc vượt ngân sách kích thước, đã giới hạn xuống 12 điểm/lượt và khuyến khích lọc tỉnh để giữ context hữu ích. Chưa nghiệm thu end-to-end truy vấn/phân tích dữ liệu thật và thao tác UI trên trình duyệt. UV cài SDK thành công, nhưng `uv lock` chưa hoàn tất do timeout PyPI/files.pythonhosted.org. Chạy `uv lock --project backend` khi kết nối ổn định rồi commit lockfile; hiện chưa có lockfile tái lập đầy đủ. SDK đã cài trong backend/.venv.

Khi hết vòng truy vấn, service yêu cầu Gemini tổng hợp bằng chứng đã có thay vì trả HTTP 422 “Đã đạt giới hạn phân tích”. Tool trùng tên/tham số trong cùng request dùng lại kết quả rồi chuyển sang tổng hợp để tránh lặp khi nguồn lỗi. Logging chỉ ghi tên tool đã cho phép, trạng thái và số lượt, không ghi tham số hay nội dung hội thoại. Kiểm thử bổ sung xác nhận dữ liệu vòng thứ năm vẫn được đưa vào câu trả lời, và tool trùng không chạy lại.
