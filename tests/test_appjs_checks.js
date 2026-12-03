// Kiểm tra nhanh static/app.js bằng node (không cần trình duyệt):
// - esc() phải thoát < > &
// - <option> danh sách truyện phải esc() tiêu đề và thể loại (lỗi 7)
// - bản sửa quá ngắn không được tự điền (cờ tooShort, lỗi 5)
// - cảnh báo cắt cụt được hiển thị (event.warning, lỗi 4)
// Chạy: node tests/test_appjs_checks.js
const fs = require("fs");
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

if (failures) process.exit(1);
console.log("\nTất cả kiểm tra app.js đều đạt.");
