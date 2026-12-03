# CHANGELOG — Istory Studio

Mỗi đợt sửa ghi một mục: lỗi gì, sửa ở file nào.

## v0.2.1 — 2026-12-03 (đổi tên tool thành Istory Studio)

- Đổi tên hiển thị "Tool Viết Truyện" thành "Istory Studio":
  `app/main.py`, `app/__init__.py`, `static/index.html`,
  `static/app.js`, `README.md`, `CHANGELOG.md`, `.gitignore`
- Đổi tiền tố biến môi trường `TRUYEN_*` thành `ISTORY_*`:
  `app/config.py`, `.env.example`, `tests/test_phase1.py`,
  `tests/test_phase2.py`
- Đổi tên thư mục dự án `truyen-tool/` thành `Istory-Studio/` (khớp tên
  repo GitHub). Tên file dữ liệu `settings.json` và `truyen.db` giữ
  nguyên để không mất truyện/key đã lưu ở v0.2.

## v0.2 — 2026-12-03 (bản đầu tiên lên Git)

Giai đoạn 1 + Giai đoạn 2 gộp trong commit đầu tiên.

- Pipeline premise → outline → beats → viết chương (streaming):
  `app/pipeline/premise.py`, `app/pipeline/outline.py`,
  `app/pipeline/beats.py`, `app/pipeline/draft.py`,
  `app/pipeline/jsoncall.py`, `prompts/premise.txt`,
  `prompts/outline.txt`, `prompts/beats.txt`, `prompts/draft_chapter.txt`
- Story Bible (nhân vật, bối cảnh, quy tắc thế giới):
  `app/pipeline/bible.py`, `prompts/bible.txt`, `app/models.py`
- Bộ nhớ nhiều chương (tự tóm tắt sau mỗi chương, chương sau viết theo
  tóm tắt): `app/pipeline/memory.py`, `prompts/memory.txt`, `app/db.py`
- Viết chương tiếp theo / viết lại, đổi giọng văn, lịch sử phiên bản:
  `app/main.py`, `static/app.js`, `static/index.html`
- Biên tập (mâu thuẫn, lặp từ, lệch giọng văn, viết lại nếu cần):
  `app/pipeline/edit.py`, `prompts/edit.txt`
- Xuất file .md và .docx: `app/exporter.py`, `requirements.txt`
  (thêm `python-docx`)
- Ô nhập API key Gemini/DeepSeek trong mục Cài đặt (giống TMP Studio),
  key chỉ lưu trong `settings.json` trên máy người dùng:
  `app/config.py`, `app/llm/factory.py`, `app/llm/gemini.py`,
  `app/llm/deepseek.py`
- SQLite lưu dự án, chương, log token và chi phí ước tính:
  `app/db.py`, `app/tokenlog.py`
- Sửa lỗi tìm thấy khi test trên máy Sen (trước khi đóng gói v0.2):
  - `app/llm/base.py` và `app/pipeline/prompts.py` bị đặt nhầm nội dung
    vào `__init__.py` nên import lỗi — tách thành file riêng.
  - `app/pipeline/prompts.py`: đường dẫn thư mục prompts tính sai một
    cấp (`app/prompts` thay vì `prompts/`) — sửa thành 3 cấp dirname.
  - `app/main.py`: f-string cắt dòng trong nhánh lỗi SSE gây SyntaxError
    — tách thành biến payload rồi yield.
  - `app/llm/base.py`: httpx đọc NO_PROXY chứa IPv6 dạng `[fd8b:...]`
    thì crash ngay khi khởi tạo ("Invalid port: ':1]'") — tự đọc proxy
    từ biến môi trường và truyền thẳng, `trust_env=False`.
