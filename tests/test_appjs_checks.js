// Kiểm tra static/app.js bằng node (không cần trình duyệt):
// - esc() phải thoát < > &
// - <option> danh sách truyện phải esc() tiêu đề và thể loại (lỗi 7)
// - bản sửa quá ngắn không được tự điền (cờ tooShort, lỗi 5)
// - cảnh báo cắt cụt được hiển thị (event.warning, lỗi 4)
// - HÀNH VI: cảnh báo cắt cụt không bị sự kiện bộ nhớ ghi đè — mô phỏng
//   chuỗi sự kiện warning rồi memory trên DOM giả (lỗi B đợt v0.2.2,
//   mục 1 đợt v0.2.3). Không chỉ kiểm tra chuỗi chữ trong file.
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
  const el = {
    id, textContent: "", value: "", innerHTML: "",
    classList: { add() {}, remove() {}, toggle() {} },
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

async function fetchStub(path, opts = {}) {
  const ok = (data) => ({ ok: true, json: async () => data });
  if (path === "/api/projects") return ok([]);
  if (path === "/api/settings") {
    return ok({ provider: "gemini", gemini_model: "", deepseek_model: "",
                temperature: "0.7",
                has_key: { gemini: false, deepseek: false } });
  }
  return ok({});
}

const alerts = [];
const sandbox = {
  document: documentStub,
  fetch: fetchStub,
  console,
  TextDecoder,
  setTimeout,
  clearTimeout,
  alert: (msg) => { alerts.push(msg); },
};
vm.createContext(sandbox);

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

async function main() {
  vm.runInContext(src, sandbox);
  // Chờ hai lần gọi API lúc nạp trang (danh sách truyện, cài đặt) xong.
  await new Promise((r) => setTimeout(r, 50));
  testWarningNotOverwritten();
  if (failures) process.exit(1);
  console.log("\nTất cả kiểm tra app.js đều đạt.");
}

main().catch((e) => {
  console.error("Lỗi khi chạy test:", e);
  process.exit(1);
});
