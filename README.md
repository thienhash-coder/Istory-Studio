# Istory Studio — v0.3.1 (Giai đoạn 2)

Tool nhận ý tưởng và tạo truyện tiếng Việt bằng pipeline nhiều bước:
ý tưởng → premise → bible → outline → beat sheet → viết từng chương
(streaming), người dùng xem và sửa được kết quả ở từng bước.

## Giai đoạn 2 gồm những gì (mới)

- **Story Bible**: nhân vật (tính cách, mục tiêu, cách nói chuyện riêng),
  bối cảnh, quy tắc thế giới — xem/sửa được, mọi chương sau đều viết theo.
- **Bộ nhớ nhiều chương**: sau mỗi chương, tool tự tóm tắt (sự kiện chính,
  trạng thái nhân vật, tình tiết đã gieo/chưa giải quyết); chương sau viết
  tiếp dựa vào tóm tắt các chương trước nên không mâu thuẫn.
- **Viết chương tiếp theo / viết lại chương**: chọn chương trong danh sách,
  viết tiếp chương chưa viết, hoặc viết lại chương đã viết (lưu thành
  phiên bản mới).
- **Đổi giọng văn**: đổi giọng cho các chương viết mới/viết lại sau này.
- **Lịch sử phiên bản**: xem lại từng bản đã viết của mỗi chương.
- **Biên tập chương**: kiểm tra mâu thuẫn với bible/chương trước, lặp từ,
  lệch giọng văn, rồi viết lại nếu cần — bấm "Áp dụng bản sửa" để lưu.
- **Xuất file**: nút xuất toàn truyện ra .md và .docx (bản mới nhất mỗi chương).
- DB cũ v0.1 tự nâng cấp lên v0.2 khi chạy (thêm cột bible/summary, giữ
  nguyên truyện đã tạo).

## Giai đoạn 1 đã có

- Nhập ý tưởng, thể loại, giọng văn, độ dài (truyện ngắn 3 chương / truyện dài 20 chương).
- Tạo premise (logline, chủ đề, giọng văn, ngôi kể) — xem/sửa được.
- Tạo outline toàn truyện (JSON, validate bằng Pydantic) — xem/sửa được.
- Chia chương thành beat sheet 5-10 cảnh.
- Viết chương có streaming (chữ hiện dần), tự kiểm tra số từ mục tiêu
  ±10% và tự viết lại 1 lần nếu lệch.
- Ô nhập API key trong mục Cài đặt, giống TMP Studio: key Gemini/DeepSeek
  chỉ lưu trong `settings.json` trên máy của bạn, có nút "Kiểm tra key".
- SQLite lưu dự án, chương, log token và chi phí ước tính từng bước.
- Prompt template tiếng Việt trong thư mục `prompts/` — sửa file là đổi
  cách viết, không cần sửa code.

## Cài đặt trên Windows

1. Cài Python 3.10 trở lên (lúc cài đặt tick chọn "Add Python to PATH").
2. Giải nén file zip vào một thư mục, vd `E:\toool\Istory-Studio\`.
3. Bấm đúp `run.bat` (lần đầu sẽ tạo môi trường ảo và cài thư viện, mất 1-2 phút).
4. Mở trình duyệt vào http://127.0.0.1:8000
5. Vào mục **Cài đặt**, dán API key:
   - Gemini (miễn phí): lấy tại https://aistudio.google.com → Get API key.
   - DeepSeek: lấy tại https://platform.deepseek.com → API Keys.
   - Bấm "Kiểm tra key" để chắc key dùng được.
6. Sang mục **Truyện**: nhập ý tưởng → "Tạo truyện" → "Tạo premise" →
   "Tạo outline" → "Tạo beat sheet" → "Viết chương 1".

Dừng tool: bấm Ctrl+C trong cửa sổ đen.

## Cài đặt trên Linux/Mac

```bash
chmod +x run.sh
./run.sh
```

## Cấu hình nâng cao (không bắt buộc)

Sao chép `.env.example` thành `.env` rồi sửa: đổi provider mặc định,
model, temperature. Key API nhập trong giao diện vẫn được ưu tiên nếu
không đặt biến môi trường. Địa chỉ chạy cố định
http://127.0.0.1:8000 — `run.bat`/`run.sh` không đọc
`ISTORY_HOST`/`ISTORY_PORT` nên hai biến này không có tác dụng.

## Chạy test (không cần key thật)

```bash
python tests/test_phase1.py
python tests/test_phase2.py
```

Test dùng client giả nằm trong file test, kiểm tra: render prompt,
premise/outline/beats/bible validate JSON, tự sửa khi JSON sai định dạng,
viết chương có streaming + tự sửa độ dài, bộ nhớ chương trước, biên tập,
lịch sử phiên bản, xuất .md/.docx, nâng cấp DB v0.1, lưu SQLite, log token.

## Hạn chế hiện tại (Giai đoạn 2)

1. Sửa outline và bible trong giao diện vẫn là sửa JSON thô (chưa có form
   sửa từng trường như premise) — giữ đúng cấu trúc JSON khi sửa.
2. Model Gemini mặc định là `gemini-3.5-flash-lite` cố định, chưa tự
   chọn model Flash mới nhất còn khỏe như TMP Studio.
3. Bước biên tập là một lần gọi AI duy nhất (kiểm tra + viết lại cùng lúc);
   truyện rất dài (trên 20 chương) sẽ cần thêm bộ nhớ dài hạn (vector
   database) để chương sau vẫn nhớ chi tiết chương đầu — chưa có.
4. Xuất .docx giữ định dạng đơn giản (tiêu đề + đoạn văn), chưa có bìa,
   mục lục hay đánh số trang.
5. Chưa gọi API thật trên máy Sen (máy Sen không gọi được Google do proxy
   chặn) — cần Thiên nhập key thật và bấm "Kiểm tra key" trên máy anh.
