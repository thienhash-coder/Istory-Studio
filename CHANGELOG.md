# CHANGELOG — Istory Studio

Mỗi đợt sửa ghi một mục: lỗi gì, sửa ở file nào.

## v0.3.1 — 2026-12-03 (đợt sửa theo review của Claude trên v0.3.0)

- Mục 1 — Bấm "Cập nhật lại bộ nhớ" hoặc "Áp dụng bản sửa" khi đang xem chương 1 (đã viết) thì nhảy sang chương 2 với ô chương rỗng, nội dung chỉnh sửa chưa lưu bị mất: handler gọi loadProject rồi mới đọc currentChapter, mà loadProject đặt lại biến này thành chương đầu tiên chưa viết. Sửa: lưu currentChapter trước khi gọi loadProject rồi đặt lại sau, cập nhật sel-chapter; cảnh báo confirm khi ô chương có nội dung chưa lưu mà bấm nút gây tải lại; nút mới "Lưu bản sửa tay" (gọi apply-edit với force=true) để lưu nội dung tự sửa, sau khi lưu gợi ý cập nhật bộ nhớ; sau khi refresh, cảnh báo các tóm tắt chương sau có thể đã lỗi thời và gợi ý refresh từng chương sau nếu cần (KHÔNG tự chạy lại hàng loạt vì tốn lượt gọi API) — `static/app.js`, `static/index.html`, `tests/test_appjs_checks.js`
- Mục 2 — Trường mau_thuan_phat_hien đã lưu vào DB ở v0.3.0 nhưng không hiển thị ở đâu: hiển thị trong tab Bộ nhớ truyện (liệt kê theo từng chương) và hiện dòng cảnh báo vàng kèm nội dung mâu thuẫn khi viết xong chương (từ sự kiện SSE memory — backend đã trả kèm mau_thuan_phat_hien trong payload nên không sửa backend), khi cập nhật lại bộ nhớ, và khi mở chương có tóm tắt chứa mâu thuẫn; chuyển sang chương khác không có mâu thuẫn thì cảnh báo mất — `static/app.js`, `static/index.html`, `static/style.css`, `tests/test_appjs_checks.js`, `tests/test_v031.py`
- Mục 3 — build_previous_context in "Trạng thái cuối chương" của MỌI chương, model dễ lẫn trạng thái cũ và hiện tại: chỉ in trạng thái cuối chương của chương GẦN NHẤT, nhãn "TRẠNG THÁI HIỆN TẠI (cuối chương N)" — `app/pipeline/memory.py`, `tests/test_v031.py`
- Mục 4 — draft.py và edit.py chỉ truyền chuong_json (outline riêng chương này) nên model không biết ai có vai ở chương sau, quy tắc bảo vệ nhân vật không thực thi được: truyền thêm outline_cac_chuong_sau (outline các chương SAU chương hiện tại: số chương, tiêu đề, mục tiêu, xung đột, diễn biến chính) vào prompts/draft_chapter.txt và prompts/edit.txt; hai prompt dùng biến này khi áp dụng quy tắc bảo vệ nhân vật (cả khi viết và khi biên tập); endpoint draft/edit tự tính danh sách chương sau từ outline toàn truyện — `app/pipeline/draft.py`, `app/pipeline/edit.py`, `prompts/draft_chapter.txt`, `prompts/edit.txt`, `app/main.py`, `tests/test_v031.py` (cập nhật 4 chỗ render trực tiếp trong `tests/test_phase1.py`, `tests/test_v022.py`, `tests/test_v030.py` để truyền thêm biến mới)
- Mục 5 — Đối chiếu chỉ so outline với bible: mở rộng để AI kiểm tra thêm mâu thuẫn NỘI BỘ bible và mâu thuẫn bible với premise; model MauThuan thêm trường loai (Literal outline_bible / bible_noi_bo / bible_premise, mặc định outline_bible nên báo cáo cũ vẫn validate, loai lạ bị từ chối); giao diện nhóm danh sách mâu thuẫn theo loai với nhãn riêng từng loại (Outline:/Bible:, Bible (1):/Bible (2):, Premise:/Bible:) — `app/models.py`, `prompts/crosscheck.txt`, `static/app.js`, `tests/test_v031.py`, `tests/test_appjs_checks.js` (app/pipeline/crosscheck.py không đổi: yêu cầu nằm trong prompt nó tải, validate nằm trong model MauThuan qua call_json)
- Mục 6 — Ví dụ trong prompt dùng tên nhân vật thật (Gô, Vàng, bà Tư, hang cáo, bầy cáo) nên AI dễ chép vào bible: đổi mọi ví dụ trong TẤT CẢ prompts/*.txt sang placeholder trung tính (Nhân vật A/B/C, Địa điểm X/Y, Phe X/Y) và thêm câu dặn KHÔNG được dùng lại tên/chi tiết trong ví dụ vào cả 8 file prompt — `prompts/bible.txt`, `prompts/memory.txt`, `prompts/edit.txt`, `prompts/crosscheck.txt`, `prompts/draft_chapter.txt`, `prompts/premise.txt`, `prompts/outline.txt`, `prompts/beats.txt`, `tests/test_v031.py`

## v0.3.0 — 2026-12-03 (đợt theo yêu cầu của Thiên, tách CODE/PROMPT)

CODE:
- Mục 1 — Thêm nút "Cập nhật lại bộ nhớ" cho từng chương: endpoint
  mới POST /api/projects/{id}/chapters/{n}/refresh-memory chạy lại
  run_summary cho phiên bản mới nhất và ghi đè summary_json (dùng
  sau khi sửa tay/áp dụng bản sửa); nút ở khu vực xem chương, chạy
  xong hiện tóm tắt mới và thông báo đã cập nhật — `app/main.py`,
  `static/index.html`, `static/app.js`, `tests/test_v030.py`,
  `tests/test_appjs_checks.js`
- Mục 2 — Thêm bước "Đối chiếu outline với bible" ngay sau khi tạo
  bible: gọi AI so sánh, trả danh sách mâu thuẫn (chi tiết A trong
  outline trái với chi tiết B trong bible), hiển thị trên giao diện
  để sửa trước khi viết chương — prompt mới `prompts/crosscheck.txt`,
  model mới MauThuan/CrossCheckReport trong `app/models.py`, pipeline
  mới `app/pipeline/crosscheck.py` (dùng call_json, tự sửa khi JSON
  hỏng), endpoint POST /api/projects/{id}/crosscheck (thiếu bible thì
  báo rõ), giao diện sau mục bible — `app/main.py`,
  `static/index.html`, `static/app.js`, `tests/test_v030.py`,
  `tests/test_appjs_checks.js`
- Mục 3 — ChapterSummary thêm trang_thai_cuoi_chuong (trạng thái cuối
  chương: vị trí, thương tích, trang phục/trang bị, ai bị bắt/chết/
  còn sống — kiểu chuỗi mô tả) và mau_thuan_phat_hien (danh sách chi
  tiết trái với chương trước); cả hai có giá trị mặc định ("" và [])
  nên tóm tắt cũ vẫn validate được; memory.txt yêu cầu AI điền hai
  trường này; build_previous_context đưa trang_thai_cuoi_chuong của
  chương trước vào prompt viết chương sau — `app/models.py`,
  `prompts/memory.txt`, `app/pipeline/memory.py`, `tests/test_v030.py`

PROMPT:
- Mục 4 — memory.txt: tinh_tiet CHỈ gồm tình tiết cốt truyện (mối đe
  dọa, bí mật, lời hứa), KHÔNG ghi thương tích, vật mang theo hay
  tình huống đang diễn ra (những thứ đó thuộc về
  trang_thai_cuoi_chuong); trích dẫn trong tóm tắt phải nguyên văn từ
  chương, không paraphrase — `prompts/memory.txt`,
  `tests/test_v030.py`
- Mục 5 — draft_chapter.txt: thứ tự ưu tiên khi xung đột là (1) sự
  kiện đã xảy ra ở chương trước, (2) bible, (3) outline — outline
  trái thì điều chỉnh nhẹ cho nhất quán thay vì làm theo outline;
  nhân vật có vai trò ở chương sau không được bị bắt/chết/biến mất ở
  chương này trừ khi outline nói rõ; không dùng câu cửa miệng mẫu
  trong bible nếu mâu thuẫn với hoàn cảnh; mỗi chương ít nhất một mốc
  thời gian theo bible — `prompts/draft_chapter.txt`,
  `tests/test_v030.py`
- Mục 6 — edit.txt: thêm mục kiểm tra nhất quán với outline và bible
  (trang bị, địa hình, mức nước, quy ước hội thoại, mốc thời gian,
  nhân vật xuất hiện đúng chương) và lỗi nội tại (tư thế cơ thể,
  khoảng cách nghe/thấy) — `prompts/edit.txt`, `tests/test_v030.py`
- Mục 7 — bible.txt và outline.txt: thêm quy_uoc_hoi_thoai,
  bo_cuc_khong_gian (khoảng cách giữa các địa điểm), cach_goi_cac_phe
  — ba trường mới trong model Bible (kiểu chuỗi, có mặc định nên
  bible cũ vẫn validate được); bible.txt yêu cầu AI tạo ba trường
  này; outline.txt yêu cầu cách xưng hô, khoảng cách di chuyển và
  cách gọi các phe nhất quán xuyên suốt (quy ước sẽ được chốt trong
  bible vì outline tạo trước bible). Sửa kèm: FakeClient trong
  test_phase2 đối chiếu theo câu mở đầu riêng của từng bước ("lập
  story bible", "lập outline") thay vì từ khóa chung — prompt đã
  render chứa cả JSON của bước khác nên đối chiếu từ khóa chung trả
  nhầm (outline nhận bible và ngược lại) — `app/models.py`,
  `prompts/bible.txt`, `prompts/outline.txt`, `tests/test_v030.py`,
  `tests/test_phase2.py`
- Test mới: `tests/test_v030.py` (tái hiện cả 7 mục, chạy offline),
  mở rộng `tests/test_appjs_checks.js` (nút cập nhật bộ nhớ, nút đối
  chiếu outline-bible).

## v0.2.5 — 2026-12-03 (sửa 2 mục theo review của Claude trên v0.2.4)

- Mục 1 — Hồi quy: cảnh báo cắt cụt bị xóa ngay khi viết xong —
  `loadChapterView` xóa `#draft-warning` vô điều kiện, mà `writeChapter`
  sau khi nhận hết luồng lại gọi `loadProject` (chuyển tạm sang chương
  chưa viết) rồi `loadChapterView` thêm lần nữa, nên dòng cảnh báo đỏ
  chỉ hiện vài mili giây rồi mất. Sửa: `handleDraftEvent` ghi lại số
  chương có cảnh báo (`warningForChapter`) và nội dung cảnh báo;
  `loadChapterView` chỉ hiện cảnh báo khi đang xem đúng chương đó,
  chuyển sang chương khác thì xóa, quay lại thì hiện lại; `writeChapter`
  và chuyển truyện khác thì đặt lại. Test mới chạy trọn `writeChapter`
  với luồng SSE bị cắt cụt (không chỉ gọi thẳng `handleDraftEvent`) —
  `static/app.js`, `tests/test_appjs_checks.js`
- Mục 2 — `_friendly_error` thay câu "Hết lượt gọi API, thử lại sau
  24 giờ" (đã có sẵn thời gian chờ thật từ `retry_delay`) bằng câu cố
  định "thử lại sau ít phút", dẫn dắt sai người dùng hết quota ngày.
  Sửa: lỗi 429 mà `exc.message` đã có câu "Hết lượt gọi API" thì dùng
  luôn câu đó — `app/main.py`, `tests/test_v025.py`

## v0.2.4 — 2026-12-03 (sửa 5 mục theo review của Claude trên v0.2.3)

- Mục 1 — Retry-After không có chặn trên: server đòi chờ 86400 giây
  thì tool chờ đủ, giao diện đứng im hàng giờ — `retry_delay` raise
  ApiError "Hết lượt gọi API, thử lại sau X phút/giờ" ngay khi
  Retry-After vượt 60 giây; cả `with_retry` lẫn vòng lặp thử lại của
  stream (Gemini/DeepSeek) đều gọi hàm này nên đều được chặn —
  `app/llm/base.py`, `tests/test_v024.py`
- Mục 2 — DeepSeek vẫn kẹp ở 8192: mặc định `deepseek_max_tokens`
  lên 32768, tối đa lên 384000 (đã kiểm chứng bằng tài liệu chính
  thức của DeepSeek: max_tokens từ 1 đến 384K; deepseek-flash cho
  tối đa 384K token đầu ra); Gemini giữ nguyên mặc định 32768, tối
  đa 65536; sửa chú thích trong `.env.example` — `app/config.py`,
  `app/llm/deepseek.py`, `.env.example`, `tests/test_v023.py`,
  `tests/test_v024.py`
- Mục 3 — chuyển sang chương khác vẫn thấy dòng đỏ "bị cắt cụt" của
  chương trước: `loadChapterView` không xóa ô cảnh báo, chỉ
  `writeChapter` xóa — xóa `#draft-warning` khi tải view của một
  chương khác, test hành vi thật bằng DOM giả (nạp truyện, giả lập
  cảnh báo, chuyển chương) — `static/app.js`,
  `tests/test_appjs_checks.js`
- Mục 4 — một tóm tắt trả tinh_tiet rỗng thì mọi tình tiết chưa giải
  quyết biến mất vĩnh viễn: `run_summary` giữ lại các tình tiết
  `da_gieo` của bản tóm tắt mới nhất trước đó khi kết quả mới rỗng
  (tóm tắt mới có tình tiết thì giữ nguyên; tình tiết đã giải quyết
  không được giữ) — `app/pipeline/memory.py`, `tests/test_v024.py`
- Mục 5 — README nói đổi được cổng trong khi `run.bat`/`run.sh` cố
  định 127.0.0.1:8000: chọn hướng (a) sửa README cho đúng thực tế
  (địa chỉ chạy cố định, `run.bat`/`run.sh` không đọc
  `ISTORY_HOST`/`ISTORY_PORT`); dọn hai biến này khỏi `.env.example`
  kèm chú thích — `README.md`, `.env.example`, `tests/test_v024.py`
- Ghi chú thêm — bản viết lại bị cắt cụt vẫn mang tóm tắt cũ mô tả
  bản cũ: chấp nhận được vì đã có cảnh báo cắt cụt, chỉ thêm ghi chú
  giải thích trong code — `app/db.py`
- Ghi chú thêm — bấm Áp dụng khi bản sửa quá ngắn mà chưa sửa gì
  trong ô chương thì tạo thêm một phiên bản giống hệt bản gốc (lỗi
  thật, đã tái hiện: server vẫn lưu vì nội dung bằng bản gốc): chặn
  ở giao diện, báo cho người dùng sửa tay hoặc biên tập lại —
  `static/app.js`, `tests/test_appjs_checks.js`
- Test mới: `tests/test_v024.py` (tái hiện cả 5 mục, chạy offline),
  mở rộng `tests/test_appjs_checks.js` (thêm test chuyển chương và
  test chặn áp dụng khi chưa sửa gì).

## v0.2.3 — 2026-12-03 (sửa 7 mục theo review của Claude trên v0.2.2)

- Mục 1 — cảnh báo cắt cụt bị sự kiện bộ nhớ ghi đè: tách xử lý sự
  kiện SSE thành hàm `handleDraftEvent`, cảnh báo hiện ở ô riêng
  `draft-warning` (sự kiện bộ nhớ chỉ ghi vào `draft-status`), thêm
  test hành vi thật mô phỏng chuỗi sự kiện warning rồi memory bằng DOM
  giả thay vì chỉ kiểm tra chuỗi chữ — `static/app.js`,
  `static/index.html`, `static/style.css`, `tests/test_appjs_checks.js`
- Mục 2 — chương bị cắt cụt vẫn gọi lại bước sửa độ dài và vẫn tóm tắt
  vào bộ nhớ: bị cắt thì bỏ qua bước sửa độ dài (chỉ cảnh báo), endpoint
  draft bỏ qua bước tóm tắt và trả sự kiện `memory_skipped` để UI báo
  rõ — `app/pipeline/draft.py`, `app/main.py`, `static/app.js`,
  `tests/test_v023.py`, `tests/test_appjs_checks.js`
- Mục 3 — giới hạn token cứng 8192/8000 chưa đưa vào cấu hình: thêm
  `gemini_max_output_tokens` (mặc định 32768, tối đa 65536) và
  `deepseek_max_tokens` (mặc định 8192, cũng là tối đa) vào config,
  `.env.example`, có dự phòng TRUYEN_*, kẹp về giới hạn provider, giá
  trị lỗi thì về mặc định; factory truyền vào client — `app/config.py`,
  `app/llm/gemini.py`, `app/llm/deepseek.py`, `app/llm/factory.py`,
  `.env.example`, `tests/test_v023.py`
- Mục 4 — giãn cách Gemini theo từng client nên không có tác dụng (factory
  tạo client mới mỗi lần gọi): chuyển thời điểm gọi cuối và khóa chờ lên
  mức module, dùng chung cho mọi client Gemini; 429 đọc header
  Retry-After (số giây hoặc ngày HTTP) để chờ đúng thời gian, không có
  thì giữ 5s/10s/20s — `app/llm/base.py`, `app/llm/gemini.py`,
  `app/llm/deepseek.py`, `tests/test_v023.py`
- Mục 5 — apply-edit chặn cả bản người dùng tự sửa tay: thêm cờ
  `force` cho request apply-edit, server cho lưu khi force=true; giao
  diện so nội dung ô chương với lúc vừa điền để biết đã sửa tay, gửi
  force=true, và vẫn hiện nút Áp dụng khi bản sửa AI quá ngắn để người
  dùng sửa tay rồi áp dụng — `app/main.py`, `static/app.js`,
  `tests/test_v023.py`, `tests/test_appjs_checks.js`
- Mục 6 — file .env không bao giờ được nạp: gọi `load_dotenv` ở đầu
  `app/config.py` (không ghi đè biến môi trường đã có sẵn), nhờ vậy bản
  dự phòng TRUYEN_* mới có tác dụng với file .env — `app/config.py`,
  `tests/test_v023.py`
- Mục 7 — tình tiết chưa giải quyết chỉ khớp khi hai chương ghi giống
  hệt chữ: chỉ lấy danh sách tình tiết mở từ tóm tắt MỚI NHẤT (prompt
  bộ nhớ đã bắt AI gộp sẵn), tóm tắt các chương trước vẫn hiện đầy đủ
  — `app/pipeline/memory.py`, `tests/test_v023.py`
- Test mới: `tests/test_v023.py` (tái hiện cả 7 mục, chạy offline),
  mở rộng `tests/test_appjs_checks.js` (DOM giả + fetch giả, mô phỏng
  hành vi thật của app.js bằng vm).

## v0.2.2 — 2026-12-03 (sửa 8 lỗi theo review của Claude trên v0.2.1)

- Lỗi 0 — file .env mẫu v0.2 bị bỏ qua lặng lẽ sau khi đổi tên biến
  môi trường: `_value()` đọc ISTORY_* trước, không có thì đọc TRUYEN_*
  làm dự phòng — `app/config.py`, `tests/test_v022.py`
- Lỗi 1 — "Áp dụng bản sửa" làm chương mất khỏi bộ nhớ: version chương
  mới không mang theo summary_json, `get_summaries` chỉ đọc bản mới
  nhất — version mới kế thừa tóm tắt của bản trước — `app/db.py`
- Lỗi 2 — tình tiết đã giải quyết vẫn bị báo chưa giải quyết:
  `build_previous_context` chỉ lọc theo từng tóm tắt riêng, tình tiết
  đã giải quyết ở chương sau vẫn hiện từ tóm tắt chương trước — gom
  các tình tiết đã giải quyết trước rồi loại khỏi danh sách mở, trùng
  nhau chỉ liệt kê một lần — `app/pipeline/memory.py`
- Lỗi 3 — bước biên tập không nhận premise: thêm `{{premise_json}}`
  vào prompt biên tập (kiểm tra cả chệch logline/chủ đề), thêm tham số
  `premise` cho `run_edit`, endpoint edit truyền premise đã lưu —
  `prompts/edit.txt`, `app/pipeline/edit.py`, `app/main.py`
- Lỗi 4 — chương dài bị cắt cụt mà không báo: kiểm tra finish reason
  ở cả hai provider (Gemini MAX_TOKENS, DeepSeek length), gắn cờ
  `truncated` vào `LLMResult`, JSON bị cắt thì báo rõ ngay thay vì tự
  sửa vô ích, stream bị cắt thì chương vẫn lưu kèm cảnh báo qua SSE
  hiển thị trên giao diện — `app/llm/base.py`, `app/llm/gemini.py`,
  `app/llm/deepseek.py`, `app/pipeline/jsoncall.py`,
  `app/pipeline/draft.py`, `static/app.js`
- Lỗi 5 — bản sửa ngắn bất thường vẫn được điền vào ô chương: bản sửa
  dưới một nửa số từ bản gốc thì không tự điền (giao diện) và không
  lưu (server, lỗi 400 rõ ràng) — `app/main.py`, `static/app.js`
- Lỗi 6 — streaming không thử lại, thử lại 429 chỉ chờ 1–2 giây: thêm
  `retry_delay` (429 chờ 5s/10s/20s, lỗi khác 1s/2s/4s), dùng cho cả
  `with_retry` và `generate_stream` (chỉ thử lại khi chưa có chữ nào,
  tránh trùng chữ) — `app/llm/base.py`, `app/llm/gemini.py`,
  `app/llm/deepseek.py`
- Lỗi 7 — log token DeepSeek khi streaming luôn bằng 0 và tên truyện
  chưa esc() trong `<option>`: gửi `stream_options.include_usage`
  khi stream, esc() tiêu đề và thể loại trong danh sách truyện —
  `app/llm/deepseek.py`, `static/app.js`,
  `tests/test_appjs_checks.js`
- Test mới: `tests/test_v022.py` (tái hiện cả 8 lỗi, chạy offline),
  `tests/test_appjs_checks.js` (kiểm tra app.js bằng node).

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
