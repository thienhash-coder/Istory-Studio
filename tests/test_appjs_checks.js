// Kiểm tra static/app.js bằng node (không cần trình duyệt):
// - esc() phải thoát < > &
// - <option> danh sách truyện phải esc() tiêu đề và thể loại (lỗi 7)
// - bản sửa quá ngắn không được tự điền (cờ tooShort, lỗi 5)
// - cảnh báo cắt cụt được hiển thị (event.warning, lỗi 4)
// - HÀNH VI (DOM giả + fetch giả, nạp thật app.js bằng vm):
//   * cảnh báo cắt cụt không bị sự kiện bộ nhớ ghi đè — mô phỏng chuỗi
//     sự kiện warning rồi memory (lỗi B đợt v0.2.2, mục 1 đợt v0.2.3)
//   * apply-edit gửi force=true khi người dùng tự sửa tay (mục 5)
// Chạy: node tests/test_appjs_checks.js
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync("static/app.js", "utf8");
let failures = 0;

function check(name, cond, detail = "") {
  console.log(`[${cond ? "OK" : "FAIL"}] ${name} ${detail}`);
  if (!cond) failures++;
}

const escMatch = src.match(/function esc\(s\) \{[^}]+\}/);
check("tìm được hàm esc() trong app.js", !!escMatch);
if (escMatch) {
  const esc = eval(`(${escMatch[0]})`);
  check("esc() thoát < > &",
        esc('<a href="x">&') === "&lt;a href=\"x\"&gt;&amp;");
}
check("<option> esc() tiêu đề truyện", src.includes("esc(p.title)"));
check("<option> esc() thể loại truyện", src.includes("esc(p.genre)"));
check("bản sửa quá ngắn có cờ tooShort", src.includes("tooShort"));
check("cảnh báo cắt cụt được hiển thị (event.warning)",
      src.includes("event.warning"));

// --- DOM giả + fetch giả để nạp app.js và mô phỏng hành vi thật ---
function makeEl(id) {
  const classes = new Set();
  const el = {
    id, textContent: "", value: "", innerHTML: "",
    classList: {
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      toggle: (c) => (classes.has(c) ? classes.delete(c) : classes.add(c)),
      contains: (c) => classes.has(c),
    },
    dataset: {}, style: {}, disabled: false,
    scrollTop: 0, scrollHeight: 0,
    _listeners: {},
    addEventListener(type, fn) {
      (this._listeners[type] = this._listeners[type] || []).push(fn);
    },
    removeEventListener() {},
    querySelectorAll: () => [],
    click() {},
  };
  return el;
}
const elements = {};
const documentStub = {
  getElementById: (id) => (elements[id] = elements[id] || makeEl(id)),
  querySelectorAll: () => [],
  createElement: () => makeEl(""),
};

const FAKE_PROJECT_SUMMARY = {
  id: 1, title: "Gô và Vàng", genre: "thiếu nhi",
};
const FAKE_PROJECT_FULL = {
  id: 1, title: "Gô và Vàng", genre: "thiếu nhi",
  length_kind: "ngan", chapters_target: 3, target_words: 200,
  provider: "gemini", total_cost_usd: 0,
  premise_json: JSON.stringify({
    logline: "Gà trống Gô bị cáo bắt đi lúc nửa đêm.",
    chu_de: "Tình bạn và lòng dũng cảm",
    giong_van: "hài hước, ấm áp", ngoi_ke: "ngôi thứ ba",
    tom_tat: "Gô kiêu ngạo, Vàng lười biếng. Cáo bắt Gô đi.",
  }),
  outline_json: JSON.stringify({
    tong_so_chuong: 3,
    chapters: [{
      so_chuong: 1, tieu_de: "Tiếng gáy lúc rạng sáng",
      muc_tieu: "Giới thiệu Gô và Vàng",
      xung_dot: "Gô chê Vàng lười, Vàng giận",
      dien_bien: ["Gô gáy", "Vàng ngủ gật", "Hai bạn cãi nhau"],
      ket_chuong: "Đêm xuống, bóng cáo lướt qua hàng rào.",
    }],
  }),
  bible_json: "",
  chapters: [],
  summaries: [],
  token_logs: [],
};
const FAKE_SETTINGS = {
  provider: "gemini", gemini_model: "", deepseek_model: "",
  temperature: "0.7", has_key: { gemini: false, deepseek: false },
};

// Chương đã viết (thay đổi theo từng test): GET /api/projects/1 trả về
// danh sách này để mô phỏng đúng luồng thật — sau khi viết xong chương 1,
// loadProject thấy chương 1 đã viết nên chuyển tạm sang chương 2.
let writtenChapters = [];
const BEATS_SHEET = {
  canh: [{
    so_canh: 1, tieu_de: "Tiếng gáy lúc rạng sáng",
    muc_tieu: "Giới thiệu Gô và Vàng",
    dien_bien: "Gô gáy đánh thức cả làng.",
    nhan_vat: ["Gô", "Vàng"],
  }],
};

// Báo cáo biên tập mà test đặt trước khi bấm nút biên tập.
let editReport = null;
const captured = { applyEditBody: null, refreshMemoryCalled: false,
                    crosscheckCalled: false };

async function fetchStub(path, opts = {}) {
  const method = opts.method || "GET";
  const ok = (data) => ({ ok: true, json: async () => data });
  if (path === "/api/projects" && method === "GET") {
    return ok([FAKE_PROJECT_SUMMARY]);
  }
  if (path === "/api/projects/1" && method === "GET") {
    return ok({ ...FAKE_PROJECT_FULL, chapters: writtenChapters });
  }
  if (/^\/api\/projects\/1\/chapters\/\d+\/versions$/.test(path)) {
    return ok([]);
  }
  if (path === "/api/settings") return ok(FAKE_SETTINGS);
  if (path === "/api/projects/1/chapters/1/edit" && method === "POST") {
    return ok(editReport);
  }
  if (path === "/api/projects/1/chapters/1/apply-edit"
      && method === "POST") {
    captured.applyEditBody = JSON.parse(opts.body);
    const words = captured.applyEditBody.content
      .split(/\s+/).filter(Boolean).length;
    return ok({ chapter_id: 5, word_count: words });
  }
  if (path === "/api/projects/1/chapters/1/refresh-memory"
      && method === "POST") {
    captured.refreshMemoryCalled = true;
    return ok({ chuong: 1, tom_tat: "Tóm tắt MỚI sau khi sửa tay.",
                su_kien_chinh: [], trang_thai_nhan_vat: [],
                tinh_tiet: [] });
  }
  if (path === "/api/projects/1/crosscheck" && method === "POST") {
    captured.crosscheckCalled = true;
    return ok({ mau_thuan: [{
      chi_tiet_outline: "Chương 2: Vàng bơi qua sông cứu Gô",
      chi_tiet_bible: "Vàng sợ nước, không dám xuống sông",
      mo_ta: "Outline cho Vàng bơi qua sông nhưng bible nói Vàng sợ nước.",
    }] });
  }
  if (path === "/api/projects/1/chapters/1/beats" && method === "POST") {
    return ok(BEATS_SHEET);
  }
  if (path === "/api/projects/1/chapters/1/draft" && method === "POST") {
    // Luồng SSE thật khi chương bị cắt cụt: delta -> done (truncated)
    // -> warning -> memory_skipped (xem app/pipeline/draft.py và
    // app/main.py). Sau khi đọc hết luồng, chương 1 coi như đã lưu.
    const sse = (obj) => `data: ${JSON.stringify(obj)}\n\n`;
    const chunks = [
      sse({ delta: "Mở đầu chương một. " }),
      sse({ done: { text: "Mở đầu chương một.", word_count: 100,
                    target_words: 200, in_range: false, repaired: false,
                    truncated: true } }),
      sse({ warning: "Cảnh báo: chương bị cắt cụt do vượt giới hạn token." }),
      sse({ memory_skipped: "Chương bị cắt cụt nên chưa cập nhật bộ nhớ." }),
    ];
    let idx = 0;
    return {
      ok: true,
      body: {
        getReader: () => ({
          read: async () => {
            if (idx >= chunks.length) {
              writtenChapters = [{
                number: 1, content: "Mở đầu chương một.",
                word_count: 100, version: 1,
                beats_json: JSON.stringify(BEATS_SHEET),
              }];
              return { done: true, value: undefined };
            }
            return { done: false,
                     value: new TextEncoder().encode(chunks[idx++]) };
          },
        }),
      },
    };
  }
  return ok({});
}

const alerts = [];
const sandbox = {
  document: documentStub,
  fetch: fetchStub,
  console,
  TextDecoder,
  TextEncoder,
  setTimeout,
  clearTimeout,
  alert: (msg) => { alerts.push(msg); },
};
vm.createContext(sandbox);

async function fireClick(id) {
  const fns = (elements[id] || {})._listeners["click"] || [];
  for (const fn of fns) await fn();
}

async function fireChange(id) {
  const fns = (elements[id] || {})._listeners["change"] || [];
  for (const fn of fns) await fn();
}

async function waitFor(cond, label, tries = 100) {
  for (let i = 0; i < tries; i++) {
    if (cond()) return true;
    await new Promise((r) => setTimeout(r, 10));
  }
  check(`chờ: ${label}`, false);
  return false;
}

const words = (n, w = "chữ") =>
  Array.from({ length: n }, () => w).join(" ");

function testWarningNotOverwritten() {
  // Mục 1: hàm xử lý sự kiện SSE phải tách riêng để test được, và cảnh
  // báo cắt cụt phải ở ô riêng (draft-warning) mà sự kiện memory không
  // ghi đè.
  check("tìm được hàm handleDraftEvent trong app.js",
        typeof sandbox.handleDraftEvent === "function");
  if (typeof sandbox.handleDraftEvent !== "function") return;
  const state = { finalText: "" };
  sandbox.handleDraftEvent(
    { warning: "Cảnh báo: chương bị cắt cụt do vượt giới hạn token." },
    1, state);
  check("cảnh báo cắt cụt hiện ở ô riêng draft-warning",
        (elements["draft-warning"] || {}).textContent
          .includes("cắt cụt"),
        `(${(elements["draft-warning"] || {}).textContent})`);
  sandbox.handleDraftEvent({ memory: { chuong: 1 } }, 1, state);
  check("sự kiện memory không ghi đè cảnh báo cắt cụt",
        (elements["draft-warning"] || {}).textContent
          .includes("cắt cụt"),
        `(${(elements["draft-warning"] || {}).textContent})`);
  check("sự kiện memory vẫn báo ở ô trạng thái",
        (elements["draft-status"] || {}).textContent
          .includes("Đã cập nhật bộ nhớ"),
        `(${(elements["draft-status"] || {}).textContent})`);
  sandbox.handleDraftEvent(
    { done: { text: "nội dung chương", word_count: 100,
              target_words: 100, in_range: true, repaired: false } },
    1, state);
  check("sự kiện done không xóa cảnh báo cắt cụt",
        (elements["draft-warning"] || {}).textContent
          .includes("cắt cụt"),
        `(${(elements["draft-warning"] || {}).textContent})`);
  check("sự kiện done vẫn cập nhật ô trạng thái như cũ",
        (elements["draft-status"] || {}).textContent === "",
        `(${(elements["draft-status"] || {}).textContent})`);
  // Mục 2b: sự kiện memory_skipped báo ở ô trạng thái, không xóa cảnh báo.
  const state2 = { finalText: "" };
  sandbox.handleDraftEvent(
    { warning: "Cảnh báo: chương bị cắt cụt do vượt giới hạn token." },
    1, state2);
  sandbox.handleDraftEvent(
    { memory_skipped: "Chương bị cắt cụt nên chưa cập nhật bộ nhớ." },
    1, state2);
  check("sự kiện memory_skipped không ghi đè cảnh báo cắt cụt",
        (elements["draft-warning"] || {}).textContent
          .includes("cắt cụt"),
        `(${(elements["draft-warning"] || {}).textContent})`);
  check("sự kiện memory_skipped báo ở ô trạng thái",
        (elements["draft-status"] || {}).textContent
          .includes("chưa cập nhật bộ nhớ"),
        `(${(elements["draft-status"] || {}).textContent})`);
}

async function testApplyEditForce() {
  // Mục 5: bấm "Áp dụng bản sửa" sau khi tự sửa tay thì UI gửi
  // force=true; bấm ngay sau khi AI tự điền (không sửa) thì force=false.
  elements["sel-project"].value = "1";
  await fireClick("btn-load");
  // Chờ tới khi loadChapterView của lần nạp này chạy xong phần đầu
  // (đặt currentChapter = 1 và draft-meta "Chương 1 chưa viết.").
  // Chờ pv-title thì không đủ: test trước đã nạp truyện nên pv-title
  // có sẵn "#1", waitFor trả về ngay trước khi loadProject kịp chạy.
  const loaded = await waitFor(
    () => (elements["draft-meta"] || { textContent: "" }).textContent
      .includes("Chương 1 chưa viết."),
    "nạp truyện");
  if (!loaded) return;
  // Giả lập chương gốc 200 từ đang hiện trong ô chương.
  elements["draft-text"].value = words(200);

  // Kịch bản A: bản sửa AI quá ngắn (55/200 từ) -> không tự điền,
  // nhưng nút Áp dụng vẫn hiện để người dùng sửa tay rồi áp dụng.
  editReport = {
    van_de: [{ loai: "lap_tu", mo_ta: "Cụm 'bỗng nhiên' lặp 3 lần",
               vi_tri: "Đoạn Vàng tỉnh dậy" }],
    ban_sua: words(55, "sửa"),
    tom_tat_sua: "Bỏ 2 lần 'bỗng nhiên'.",
  };
  await fireClick("btn-edit");
  check("bản sửa quá ngắn không tự điền vào ô chương",
        elements["draft-text"].value.split(/\s+/)
          .filter(Boolean).length === 200);
  check("bản sửa quá ngắn nhưng nút Áp dụng vẫn hiện để sửa tay",
        !elements["btn-apply-edit"].classList.contains("hidden"));
  elements["draft-text"].value = words(40, "tay");
  captured.applyEditBody = null;
  await fireClick("btn-apply-edit");
  check("áp dụng sau khi sửa tay thì gửi force=true",
        captured.applyEditBody
          && captured.applyEditBody.force === true
          && captured.applyEditBody.content === words(40, "tay"),
        `(${JSON.stringify(captured.applyEditBody)})`);

  // Kịch bản B: bản sửa đủ dài (150/200 từ) -> tự điền; bấm áp dụng
  // ngay không sửa gì thêm thì force=false.
  elements["draft-text"].value = words(200);
  editReport = {
    van_de: [{ loai: "lap_tu", mo_ta: "Cụm 'bỗng nhiên' lặp 3 lần",
               vi_tri: "Đoạn Vàng tỉnh dậy" }],
    ban_sua: words(150, "sửa"),
    tom_tat_sua: "Bỏ 2 lần 'bỗng nhiên'.",
  };
  await fireClick("btn-edit");
  check("bản sửa đủ dài được tự điền vào ô chương",
        elements["draft-text"].value === words(150, "sửa"));
  captured.applyEditBody = null;
  await fireClick("btn-apply-edit");
  check("áp dụng ngay bản AI điền (không sửa tay) thì force=false",
        captured.applyEditBody
          && captured.applyEditBody.force === false,
        `(${JSON.stringify(captured.applyEditBody)})`);
}

async function testDraftWarningClearedOnChapterSwitch() {
  // Mục 3 (v0.2.4): chuyển sang chương khác thì ô cảnh báo cắt cụt
  // của chương trước phải biến mất — mô phỏng chuỗi sự kiện thật:
  // nạp truyện -> chương 1 bị cắt cụt -> chuyển sang chương 2.
  elements["sel-project"].value = "1";
  await fireClick("btn-load");
  const loaded = await waitFor(
    () => (elements["pv-title"] || { textContent: "" }).textContent
      .includes("#1"),
    "nạp truyện (cảnh báo chương)");
  if (!loaded) return;
  const state = { finalText: "" };
  sandbox.handleDraftEvent(
    { warning: "Cảnh báo: chương bị cắt cụt do vượt giới hạn token." },
    1, state);
  check("chương 1 hiện cảnh báo cắt cụt trước khi chuyển chương",
        (elements["draft-warning"] || {}).textContent.includes("cắt cụt"));
  elements["sel-chapter"].value = "2";
  await fireChange("sel-chapter");
  const switched = await waitFor(
    () => (elements["draft-meta"] || { textContent: "" }).textContent
      .includes("Chương 2 chưa viết."),
    "chuyển sang chương 2");
  if (!switched) return;
  check("chuyển sang chương 2 thì ô cảnh báo cắt cụt được xóa",
        (elements["draft-warning"] || {}).textContent === "",
        `(${(elements["draft-warning"] || {}).textContent})`);
}

async function testApplyEditBlockedWhenNothingChanged() {
  // Ghi chú 2 (v0.2.4): bản sửa quá ngắn nên không tự điền, người dùng
  // bấm Áp dụng luôn mà chưa sửa gì thì KHÔNG được tạo phiên bản mới
  // (trước đây server vẫn lưu vì nội dung bằng bản gốc, tạo một bản
  // giống hệt bản gốc).
  elements["draft-text"].value = words(200);
  editReport = {
    van_de: [{ loai: "lap_tu", mo_ta: "Cụm 'bỗng nhiên' lặp 3 lần",
               vi_tri: "Đoạn Vàng tỉnh dậy" }],
    ban_sua: words(55, "sửa"),
    tom_tat_sua: "Bỏ 2 lần 'bỗng nhiên'.",
  };
  await fireClick("btn-edit");
  check("bản sửa quá ngắn không tự điền (chuẩn bị chặn áp dụng)",
        elements["draft-text"].value.split(/\s+/)
          .filter(Boolean).length === 200);
  captured.applyEditBody = null;
  const alertsBefore = alerts.length;
  await fireClick("btn-apply-edit");
  check("áp dụng khi chưa sửa gì thì không gửi yêu cầu lên server",
        captured.applyEditBody === null,
        `(${JSON.stringify(captured.applyEditBody)})`);
  check("áp dụng khi chưa sửa gì thì báo cho người dùng biết",
        alerts.length > alertsBefore
          && alerts.slice(alertsBefore).join(" ")
            .includes("chưa được điền"),
        `(${JSON.stringify(alerts.slice(alertsBefore))})`);
}

async function testWriteChapterKeepsWarning() {
  // Mục 1 (v0.2.5, hồi quy mục 3 đợt v0.2.4): chạy TRỌN writeChapter
  // với luồng SSE bị cắt cụt — cảnh báo đỏ phải còn sau khi viết xong
  // (writeChapter gọi loadProject rồi loadChapterView, ở v0.2.4 hai lần
  // gọi này xóa mất cảnh báo chỉ sau vài mili giây), chuyển sang chương
  // khác thì phải rỗng, quay lại chương đó thì hiện lại.
  writtenChapters = [];
  elements["sel-project"].value = "1";
  await fireClick("btn-load");
  const loaded = await waitFor(
    () => (elements["draft-meta"] || { textContent: "" }).textContent
      .includes("Chương 1 chưa viết."),
    "nạp truyện (viết chương bị cắt)");
  if (!loaded) return;
  const alertsBefore = alerts.length;
  await fireClick("btn-draft");
  check("viết chương không báo lỗi (alert)",
        alerts.length === alertsBefore,
        `(${JSON.stringify(alerts.slice(alertsBefore))})`);
  check("sau khi writeChapter kết thúc, cảnh báo cắt cụt vẫn còn",
        (elements["draft-warning"] || {}).textContent.includes("cắt cụt"),
        `(${(elements["draft-warning"] || {}).textContent})`);
  // Chuyển sang chương 2: cảnh báo của chương 1 phải biến mất.
  elements["sel-chapter"].value = "2";
  await fireChange("sel-chapter");
  const switched = await waitFor(
    () => (elements["draft-meta"] || { textContent: "" }).textContent
      .includes("Chương 2 chưa viết."),
    "chuyển sang chương 2 (sau khi viết)");
  if (!switched) return;
  check("chuyển sang chương 2 thì ô cảnh báo cắt cụt được xóa",
        (elements["draft-warning"] || {}).textContent === "",
        `(${(elements["draft-warning"] || {}).textContent})`);
  // Quay lại chương 1: cảnh báo hiện lại.
  elements["sel-chapter"].value = "1";
  await fireChange("sel-chapter");
  const back = await waitFor(
    () => (elements["draft-meta"] || { textContent: "" }).textContent
      .includes("Đã lưu chương 1"),
    "quay lại chương 1");
  if (!back) return;
  check("quay lại chương 1 thì cảnh báo cắt cụt hiện lại",
        (elements["draft-warning"] || {}).textContent.includes("cắt cụt"),
        `(${(elements["draft-warning"] || {}).textContent})`);
}

async function testRefreshMemoryButton() {
  // Mục 1 (v0.3.0): nút "Cập nhật lại bộ nhớ" gọi đúng endpoint
  // refresh-memory của chương đang xem và báo đã cập nhật xong.
  writtenChapters = [];
  elements["sel-project"].value = "1";
  await fireClick("btn-load");
  const loaded = await waitFor(
    () => (elements["draft-meta"] || { textContent: "" }).textContent
      .includes("Chương 1 chưa viết."),
    "nạp truyện (cập nhật bộ nhớ)");
  if (!loaded) return;
  captured.refreshMemoryCalled = false;
  await fireClick("btn-refresh-memory");
  check("bấm 'Cập nhật lại bộ nhớ' thì gọi đúng endpoint refresh-memory",
        captured.refreshMemoryCalled === true,
        `(${captured.refreshMemoryCalled})`);
  check("cập nhật bộ nhớ xong thì báo ở ô trạng thái",
        (elements["draft-status"] || {}).textContent
          .includes("Đã cập nhật lại bộ nhớ"),
        `(${(elements["draft-status"] || {}).textContent})`);
}

async function testCrosscheckButton() {
  // Mục 2 (v0.3.0): nút "Đối chiếu outline với bible" gọi đúng
  // endpoint crosscheck và hiển thị danh sách mâu thuẫn để sửa.
  writtenChapters = [];
  elements["sel-project"].value = "1";
  await fireClick("btn-load");
  const loaded = await waitFor(
    () => (elements["draft-meta"] || { textContent: "" }).textContent
      .includes("Chương 1 chưa viết."),
    "nạp truyện (đối chiếu outline-bible)");
  if (!loaded) return;
  captured.crosscheckCalled = false;
  await fireClick("btn-crosscheck");
  check("bấm 'Đối chiếu outline với bible' thì gọi đúng endpoint",
        captured.crosscheckCalled === true,
        `(${captured.crosscheckCalled})`);
  const view = (elements["crosscheck-view"] || {}).innerHTML || "";
  check("đối chiếu xong hiển thị mâu thuẫn Vàng bơi qua sông",
        view.includes("bơi qua sông") && view.includes("sợ nước"),
        `(${view.slice(0, 200)})`);
}

async function main() {
  vm.runInContext(src, sandbox);
  // Chờ hai lần gọi API lúc nạp trang (danh sách truyện, cài đặt) xong.
  await new Promise((r) => setTimeout(r, 50));
  testWarningNotOverwritten();
  await testDraftWarningClearedOnChapterSwitch();
  await testApplyEditForce();
  await testApplyEditBlockedWhenNothingChanged();
  await testWriteChapterKeepsWarning();
  await testRefreshMemoryButton();
  await testCrosscheckButton();
  if (failures) process.exit(1);
  console.log("\nTất cả kiểm tra app.js đều đạt.");
}

main().catch((e) => {
  console.error("Lỗi khi chạy test:", e);
  process.exit(1);
});
