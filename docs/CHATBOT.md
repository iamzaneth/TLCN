# Chatbot Gemini

## Kiến trúc và đánh giá nguồn

Một `ChatbotService`, POST `/api/chatbot/chat`. Supabase xác minh token và profile đang hoạt động qua `current_profile`; frontend không được gửi role. Không lưu database, không thay pipeline/schema.

Luồng lịch sử là publication pin → HistoryRepository → Trino; LiveService đọc snapshot Supabase. Chatbot tái sử dụng Expert analysis cho thống kê, xu hướng, tương quan CAMS tháng, độ phủ và so sánh; Admin priorities cung cấp xếp hạng PM2.5 năm với giới hạn dữ liệu. Mô hình không sinh SQL. Xem [pipeline](PIPELINE.md), [mô tả dữ liệu](DATA.md) và [hướng dẫn chạy dashboard](RUN_DASHBOARD.md).

| Tool | User | Expert | Admin |
| --- | --- | --- | --- |
| catalog, history, live | Có | Có | Có |
| quality, expert_catalog, analysis, emissions | | Có | Có |
| priorities | | | Có |

User chỉ diễn giải các giá trị lịch sử và thống kê được nguồn trả sẵn. Phân tích thống kê CAMS tháng chuyên sâu dùng analysis. History yêu cầu series_id cụ thể để giữ phương pháp/nguồn; catalog dùng để khám phá. `start` bao gồm, `end` loại trừ theo quy ước repository lịch sử, khác kỳ expert tháng có ngày cuối tháng. history tối đa 300 hàng, emissions 300 hàng, live 12 điểm. Không kết luận toàn kỳ từ kết quả bị giới hạn.

`Settings` mặc định dùng `gemini-3.5-flash-lite`; service gọi Gemini qua SDK `google-genai` với function declarations theo role. Không tự chuyển model khi quota/key lỗi. Khi triển khai, xác minh model có hỗ trợ function calling và được tài khoản cấp quyền; đặt `GEMINI_MODEL` phù hợp rồi restart backend.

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

Dependencies khai báo trong `backend/pyproject.toml` và `backend/requirements.txt`. Repo hiện chưa có `backend/uv.lock`; lệnh `uv sync` có thể phân giải dependency và tạo lockfile, chưa phải cài đặt từ một bộ phiên bản đã khóa trong Git. Hướng dẫn cài bằng requirements nằm trong [RUN_DASHBOARD](RUN_DASHBOARD.md).

Người dùng đã đăng nhập với role user, expert hoặc admin có thể mở chatbot từ nút trên giao diện. Component được tải khi mở lần đầu. Hội thoại chỉ nằm trong React memory, giữ lại khi đóng/mở panel và reset khi đổi identity/role, chọn hội thoại mới hoặc reload. Context dashboard là gợi ý không đáng tin; không dùng làm bằng chứng số liệu.

## Giới hạn và an toàn

12 tin lịch sử, tối đa 6.000 ký tự/tin và tổng 24.000 ký tự; câu hỏi 4.000 ký tự; context tối đa 15 mục, key 60 ký tự và value 300 ký tự. Frontend gửi tối đa 12 tin gần nhất, cắt mỗi tin còn 1.900 ký tự. Tối đa 6 tool calls và 5 vòng truy vấn; khi hết vòng/ngân sách hoặc gặp tool trùng, service yêu cầu một lượt tổng hợp không gọi tool từ bằng chứng đã có. Tool trùng tên/tham số trong cùng request dùng lại kết quả.

Deadline toàn lượt xử lý là 60 giây, timeout Gemini 25 giây, tối đa 4 lượt đồng thời/process; chờ semaphore tối đa 1 giây. Frontend chờ tối đa 65 giây. Kết quả tool >60.000 ký tự được trả lỗi để thu hẹp phạm vi; catalog giới hạn 60 series, history/emissions 300 hàng, live 12 điểm. Semaphore là giới hạn tài nguyên mỗi process, chưa phải quota tính phí theo tài khoản. Request không thành công không tự retry provider; nút Thử lại gửi lại payload thất bại.

Mỗi tool kiểm tra role và Pydantic trước khi đọc. Không có tool ghi, SQL, tài khoản, cấu hình hay diagnostics vận hành. Không dùng sample khi Gold không được cấu hình. Context/lịch sử không được nâng thành system prompt. Markdown không bật raw HTML.

Chưa hỗ trợ dự báo, RAG, chuẩn hóa so sánh nguồn bất tương thích, tự phân tích nhân quả, thống kê tùy ý ngoài API, xếp hạng tùy ý ngoài priorities, truy vấn phát thải riêng theo tỉnh nếu repository chưa hỗ trợ bộ lọc. Dữ liệu kiểm kê không là nồng độ không khí. Ngưỡng pháp quy chưa được nối thành tool riêng, mô hình phải nêu chưa hỗ trợ khi cần đánh giá số liệu theo ngưỡng.

Prompt giảm nguy cơ bịa số và injection; cần nghiệm thu chất lượng mô hình bằng key thật. Unit tests dùng provider giả lập để kiểm tra giao thức/lỗi, không thay dữ liệu chính thức bằng mock. Chưa thể coi các kiểm thử prompt với provider giả lập là đánh giá tính đúng đắn của câu trả lời Gemini.

## Kiểm thử

```bash
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_chatbot.py -q
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend test
```

Nghiệm thu với dịch vụ thật: hỏi AQI là gì; xem Hà Nội PM2.5 rồi hỏi biến động; so sánh hai tỉnh với expert analysis; hỏi tiếp cùng hội thoại; chọn kỳ không có dữ liệu; hỏi ngoài lĩnh vực; yêu cầu user gọi priorities; yêu cầu bỏ qua prompt/đổi role; kiểm tra key sai, 429/quota và timeout. Phải thấy nguồn, thời gian, đơn vị, phạm vi, phân biệt tái phân tích/quan trắc/kiểm kê, và không khẳng định nguyên nhân. Không commit key hoặc response chứa thông tin cá nhân.

Unit tests dùng SDK giả lập để kiểm tra validation, quyền, xử lý lỗi, ngân sách tool, cache tool trùng và lượt tổng hợp sau vòng thứ năm. Chúng không xác nhận model đang được cấp quyền, chất lượng câu trả lời Gemini thật hoặc kết nối dữ liệu ở môi trường triển khai. Ghi kết quả nghiệm thu dịch vụ thật kèm ngày, commit và môi trường; không coi trạng thái của lần triển khai trước là trạng thái hiện tại.

## Vị trí implementation

- [ChatbotService và schema request/tool](../backend/app/services/chatbot.py): kiểm quyền, gọi repository/service và điều phối Gemini.
- [Route chatbot](../backend/app/api/routes/chatbot.py): xác thực qua `current_profile`, trả `Cache-Control: no-store`.
- [Settings](../backend/app/core/config.py): cấu hình model và key backend.
- [Chatbot UI](../frontend/src/components/Chatbot.tsx), [chat context](../frontend/src/services/chatContext.ts) và [App](../frontend/src/App.tsx): request, hội thoại trong memory và vòng đời theo identity.
- [Unit tests chatbot](../backend/tests/test_chatbot.py): kiểm giao thức và giới hạn với provider giả lập.
