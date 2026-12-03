// Istory Studio v0.3.1 — giao diện Giai đoạn 2.
let currentProject = null;
let currentBeats = null;
let currentChapter = 1;
let editedText = null;
// Nội dung trong ô chương ngay sau khi biên tập điền xong (hoặc bản gốc
// khi bản sửa quá ngắn nên không tự điền): so với giá trị này để biết
// người dùng đã sửa tay hay chưa (xem nút Áp dụng bản sửa).
let filledText = null;
// Số chương đang có cảnh báo cắt cụt (null nếu không có) và nội dung
// cảnh báo đó: loadChapterView chỉ hiện cảnh báo khi đang xem đúng
// chương bị cắt, chuyển sang chương khác thì xóa, quay lại thì hiện
// lại. Cần cả hai biến vì writeChapter gọi loadProject (chuyển tạm sang
// chương chưa viết) rồi mới gọi loadChapterView cho chương vừa viết —
// chỉ "không xóa khi trùng chương" thì cảnh báo vẫn bị xóa ở bước giữa
// (hồi quy mục 3 đợt v0.2.4).
let warningForChapter = null;
let warningText = "";

const $ = (id) => document.getElementById(id);

async function api(path, method = "GET", body = null) {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : null,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Lỗi HTTP ${res.status}`);
  return data;
}

function esc(s) {
  return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

// --- Tabs ---
document.querySelectorAll("nav button").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("nav button").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    document.querySelectorAll("main > section").forEach((s) => s.classList.add("hidden"));
    $(btn.dataset.tab).classList.remove("hidden");
  });
});

// --- Tạo truyện ---
$("btn-create").addEventListener("click", async () => {
  const msg = $("create-msg");
  msg.textContent = "Đang tạo...";
  try {
    const project = await api("/api/projects", "POST", {
      title: $("f-title").value.trim(),
      idea: $("f-idea").value.trim(),
      genre: $("f-genre").value,
      voice: $("f-voice").value.trim(),
      length_kind: $("f-length").value,
      target_words: parseInt($("f-words").value, 10) || 2000,
    });
    msg.textContent = "Đã tạo truyện.";
    await refreshProjectList(project.id);
  } catch (e) {
    msg.textContent = e.message;
  }
});

async function refreshProjectList(selectId = null) {
  const projects = await api("/api/projects");
  const sel = $("sel-project");
  sel.innerHTML = projects.map((p) =>
    `<option value="${p.id}">#${p.id} ${esc(p.title)} (${esc(p.genre)})</option>`).join("");
  if (selectId) sel.value = String(selectId);
  if (sel.value) loadProject(parseInt(sel.value, 10));
}

$("btn-load").addEventListener("click", () => {
  if ($("sel-project").value) loadProject(parseInt($("sel-project").value, 10));
});

async function loadProject(id) {
  // Chuyển sang truyện khác thì cảnh báo cắt cụt của truyện cũ hết
  // hiệu lực. Nạp lại cùng truyện (writeChapter gọi sau khi viết xong)
  // thì giữ nguyên để loadChapterView còn hiện lại được.
  if (currentProject && currentProject.id !== id) {
    warningForChapter = null;
    warningText = "";
  }
  const p = await api(`/api/projects/${id}`);
  currentProject = p;
  currentBeats = null;
  currentChapter = 1;
  $("project-view").classList.remove("hidden");
  $("pv-title").textContent = `#${p.id} ${p.title}`;
  $("pv-meta").textContent =
    `${p.genre} · ${p.length_kind === "ngan" ? "truyện ngắn" : "truyện dài"} ` +
    `· ${p.chapters_target} chương · ${p.target_words} từ/chương · ` +
    `provider: ${p.provider} · đã tốn khoảng $${(p.total_cost_usd || 0).toFixed(4)}`;
  fillPremise(p.premise_json ? JSON.parse(p.premise_json) : null);
  $("outline-json").value = p.outline_json || "";
  renderOutline(p.outline_json ? JSON.parse(p.outline_json) : null);
  $("bible-json").value = p.bible_json || "";
  renderBible(p.bible_json ? JSON.parse(p.bible_json) : null);
  // Chương: chọn chương 1 hoặc chương đầu chưa viết.
  const written = new Set((p.chapters || []).map((c) => c.number));
  const sel = $("sel-chapter");
  sel.innerHTML = Array.from({ length: p.chapters_target }, (_, i) => i + 1)
    .map((n) => `<option value="${n}">Chương ${n}${written.has(n) ? " ✓" : ""}</option>`).join("");
  let firstUnwritten = 1;
  for (let n = 1; n <= p.chapters_target; n++) {
    if (!written.has(n)) { firstUnwritten = n; break; }
    firstUnwritten = n;
  }
  sel.value = String(firstUnwritten);
  currentChapter = firstUnwritten;
  await loadChapterView();
  renderMemory(p.summaries || []);
  renderCosts(p.token_logs || []);
}

$("sel-chapter").addEventListener("change", async () => {
  currentChapter = parseInt($("sel-chapter").value, 10);
  await loadChapterView();
});

async function loadChapterView() {
  if (!currentProject) return;
  const p = currentProject;
  const ch = (p.chapters || []).find((c) => c.number === currentChapter);
  $("beats-view").innerHTML = "";
  $("edit-view").innerHTML = "";
  // Cảnh báo cắt cụt: chỉ hiện khi đang xem đúng chương bị cắt.
  // Chuyển sang chương khác thì xóa, quay lại chương đó thì hiện lại.
  if (currentChapter === warningForChapter) {
    $("draft-warning").textContent = warningText;
  } else {
    $("draft-warning").textContent = "";
  }
  // Cảnh báo vàng về mâu thuẫn: lấy từ tóm tắt đã lưu của chương
  // đang xem (nếu có), chuyển chương khác thì tự xóa.
  const summary = (p.summaries || [])
    .find((s) => s.chuong === currentChapter);
  showMemoryWarning(summary || null);
  $("btn-apply-edit").classList.add("hidden");
  editedText = null;
  filledText = null;
  currentBeats = null;
  if (ch) {
    $("draft-text").value = ch.content || "";
    $("draft-meta").textContent =
      `Đã lưu chương ${currentChapter} (bản v${ch.version}): ${ch.word_count} từ.`;
    if (ch.beats_json) {
      try { currentBeats = JSON.parse(ch.beats_json); } catch (e) { /* bỏ qua */ }
      if (currentBeats) renderBeats(currentBeats);
    }
  } else {
    $("draft-text").value = "";
    $("draft-meta").textContent = `Chương ${currentChapter} chưa viết.`;
  }
  const versions = await api(`/api/projects/${p.id}/chapters/${currentChapter}/versions`);
  $("versions-view").innerHTML = versions.length
    ? versions.map((v) =>
        `<div><a href="#" data-vid="${v.id}" data-v="${v.version}">Bản v${v.version}</a> — ` +
        `${v.word_count} từ — ${new Date(v.created_at * 1000).toLocaleString("vi-VN")}</div>`).join("")
    : "Chưa có bản nào.";
  $("versions-view").querySelectorAll("a[data-vid]").forEach((a) => {
    a.addEventListener("click", async (ev) => {
      ev.preventDefault();
      const v = versions.find((x) => String(x.id) === a.dataset.vid);
      if (v) {
        $("draft-text").value = v.content;
        $("draft-meta").textContent =
          `Đang xem bản v${v.version} của chương ${currentChapter} (${v.word_count} từ). ` +
          `Bấm "Viết chương này" để viết lại thành bản mới.`;
      }
    });
  });
}

function fillPremise(premise) {
  $("p-logline").value = premise?.logline || "";
  $("p-chude").value = premise?.chu_de || "";
  $("p-giongvan").value = premise?.giong_van || "";
  $("p-ngoike").value = premise?.ngoi_ke || "";
  $("p-tomtat").value = premise?.tom_tat || "";
}

function readPremise() {
  return {
    logline: $("p-logline").value.trim(),
    chu_de: $("p-chude").value.trim(),
    giong_van: $("p-giongvan").value.trim(),
    ngoi_ke: $("p-ngoike").value.trim(),
    tom_tat: $("p-tomtat").value.trim(),
  };
}

function renderOutline(outline) {
  const view = $("outline-view");
  if (!outline) { view.innerHTML = ""; return; }
  view.innerHTML = outline.chapters.map((c) =>
    `<div class="chapter"><b>Chương ${c.so_chuong}: ${esc(c.tieu_de)}</b><br>` +
    `Mục tiêu: ${esc(c.muc_tieu)}<br>Xung đột: ${esc(c.xung_dot)}<br>` +
    `Diễn biến: ${esc(c.dien_bien.join(" → "))}<br>Kết chương: ${esc(c.ket_chuong)}</div>`).join("");
}

function renderBible(bible) {
  const view = $("bible-view");
  if (!bible) { view.innerHTML = ""; return; }
  view.innerHTML =
    `<div class="chapter"><b>Bối cảnh:</b> ${esc(bible.boi_canh)}<br>` +
    `<b>Quy tắc thế giới:</b> ${(bible.quy_tac_the_gioi || []).map(esc).join("; ")}</div>` +
    (bible.nhan_vat || []).map((nv) =>
      `<div class="chapter"><b>${esc(nv.ten)}</b> (${esc(nv.vai_tro)})<br>` +
      `Tính cách: ${esc(nv.tinh_cach)}<br>Mục tiêu: ${esc(nv.muc_tieu)}<br>` +
      `Cách nói: ${esc(nv.cach_noi)}${nv.ghi_chu ? `<br>Ghi chú: ${esc(nv.ghi_chu)}` : ""}</div>`).join("");
}

function renderBeats(sheet) {
  $("beats-view").innerHTML = sheet.canh.map((b) =>
    `<div class="chapter"><b>Cảnh ${b.so_canh}: ${esc(b.tieu_de)}</b><br>` +
    `Mục tiêu: ${esc(b.muc_tieu)}<br>${esc(b.dien_bien)}<br>` +
    `Nhân vật: ${esc((b.nhan_vat || []).join(", "))}</div>`).join("");
}

function renderMemory(summaries) {
  $("memory-view").innerHTML = summaries.length
    ? summaries.map((s) =>
        `<div class="chapter"><b>Chương ${s.chuong}:</b> ${esc(s.tom_tat)}<br>` +
        `Sự kiện: ${esc((s.su_kien_chinh || []).join("; "))}<br>` +
        `Tình tiết chưa giải quyết: ${esc((s.tinh_tiet || [])
          .filter((t) => t.trang_thai === "da_gieo")
          .map((t) => t.noi_dung).join("; ") || "không có")}` +
        ((s.mau_thuan_phat_hien || []).length
          ? `<br><b>Mâu thuẫn phát hiện:</b> ${esc(s.mau_thuan_phat_hien.join("; "))}`
          : "") +
        `</div>`).join("")
    : "Chưa có chương nào được viết.";
}

// Hiện/cập nhật dòng cảnh báo vàng về mâu thuẫn của một chương (mục 2
// đợt v0.3.1): tóm tắt có mau_thuan_phat_hien thì hiện kèm nội dung,
// không có thì xóa. Dùng sau khi viết xong chương, cập nhật lại bộ
// nhớ, và khi mở một chương (lấy từ tóm tắt đã lưu của chương đó).
function showMemoryWarning(summary) {
  const list = (summary && summary.mau_thuan_phat_hien) || [];
  $("memory-warning").textContent = list.length
    ? `Cảnh báo: chương ${summary.chuong} có mâu thuẫn với chương trước: ${list.join("; ")}`
    : "";
}

function renderCosts(logs) {
  const total = logs.reduce((s, l) => s + (l.cost_usd || 0), 0);
  $("cost-view").innerHTML = logs.length
    ? logs.map((l) => `${esc(l.step)}: ${esc(l.provider)}/${esc(l.model)} — ` +
        `${l.prompt_tokens} in + ${l.completion_tokens} out token` +
        (l.cost_usd != null ? ` — $${l.cost_usd.toFixed(4)}` : " — chưa rõ giá")).join("<br>") +
      `<br><b>Tổng ước tính: $${total.toFixed(4)}</b>`
    : "Chưa gọi AI lần nào.";
}

// --- Premise ---
$("btn-premise").addEventListener("click", async () => {
  if (!currentProject) return;
  const btn = $("btn-premise");
  btn.disabled = true; btn.textContent = "Đang tạo premise...";
  try {
    fillPremise(await api(`/api/projects/${currentProject.id}/premise`, "POST"));
  } catch (e) { alert(e.message); }
  finally { btn.disabled = false; btn.textContent = "Tạo premise"; }
});

$("btn-premise-save").addEventListener("click", async () => {
  if (!currentProject) return;
  try {
    await api(`/api/projects/${currentProject.id}/premise`, "PUT", readPremise());
    alert("Đã lưu premise.");
  } catch (e) { alert(e.message); }
});

// --- Outline ---
$("btn-outline").addEventListener("click", async () => {
  if (!currentProject) return;
  const btn = $("btn-outline");
  btn.disabled = true; btn.textContent = "Đang tạo outline...";
  try {
    const outline = await api(`/api/projects/${currentProject.id}/outline`, "POST");
    $("outline-json").value = JSON.stringify(outline, null, 2);
    renderOutline(outline);
  } catch (e) { alert(e.message); }
  finally { btn.disabled = false; btn.textContent = "Tạo outline"; }
});

$("btn-outline-save").addEventListener("click", async () => {
  if (!currentProject) return;
  try {
    const outline = JSON.parse($("outline-json").value);
    await api(`/api/projects/${currentProject.id}/outline`, "PUT", outline);
    renderOutline(outline);
    alert("Đã lưu outline.");
  } catch (e) { alert(e.message); }
});

// --- Bible ---
$("btn-bible").addEventListener("click", async () => {
  if (!currentProject) return;
  const btn = $("btn-bible");
  btn.disabled = true; btn.textContent = "Đang tạo bible...";
  try {
    const bible = await api(`/api/projects/${currentProject.id}/bible`, "POST");
    $("bible-json").value = JSON.stringify(bible, null, 2);
    renderBible(bible);
  } catch (e) { alert(e.message); }
  finally { btn.disabled = false; btn.textContent = "Tạo bible"; }
});

$("btn-bible-save").addEventListener("click", async () => {
  if (!currentProject) return;
  try {
    const bible = JSON.parse($("bible-json").value);
    await api(`/api/projects/${currentProject.id}/bible`, "PUT", bible);
    renderBible(bible);
    alert("Đã lưu bible.");
  } catch (e) { alert(e.message); }
});

// --- Đối chiếu outline với bible ---
$("btn-crosscheck").addEventListener("click", async () => {
  if (!currentProject) return;
  const btn = $("btn-crosscheck");
  btn.disabled = true; btn.textContent = "Đang đối chiếu...";
  try {
    const report = await api(`/api/projects/${currentProject.id}/crosscheck`, "POST");
    renderCrosscheck(report);
  } catch (e) { alert(e.message); }
  finally { btn.disabled = false; btn.textContent = "Đối chiếu outline với bible"; }
});

function renderCrosscheck(report) {
  const view = $("crosscheck-view");
  const list = report.mau_thuan || [];
  if (!list.length) {
    view.innerHTML = "<p><b>Không tìm thấy mâu thuẫn nào.</b> Outline và bible nhất quán, có thể viết chương.</p>";
    return;
  }
  // Nhóm theo loại mâu thuẫn (mục 5 đợt v0.3.1): báo cáo cũ không có
  // trường loai thì về nhóm outline_bible (mặc định của model).
  const groups = [
    ["outline_bible", "Mâu thuẫn outline với bible", "Outline:", "Bible:"],
    ["bible_noi_bo", "Mâu thuẫn nội bộ bible", "Bible (1):", "Bible (2):"],
    ["bible_premise", "Mâu thuẫn bible với premise", "Premise:", "Bible:"],
  ];
  let html = `<p><b>Tìm thấy ${list.length} mâu thuẫn — sửa outline/bible rồi chạy đối chiếu lại trước khi viết chương:</b></p>`;
  for (const [loai, heading, labelA, labelB] of groups) {
    const items = list.filter((m) => (m.loai || "outline_bible") === loai);
    if (!items.length) continue;
    html += `<h4>${heading} (${items.length})</h4>` + items.map((m) =>
      `<div class="chapter"><b>${labelA}</b> ${esc(m.chi_tiet_outline)}<br>` +
      `<b>${labelB}</b> ${esc(m.chi_tiet_bible)}<br>${esc(m.mo_ta)}</div>`).join("");
  }
  view.innerHTML = html;
}

// --- Beats + viết chương (streaming) ---
// Xử lý một sự kiện SSE khi viết chương. Tách riêng thành hàm để test
// được hành vi (không chỉ kiểm tra chuỗi chữ trong file). Cảnh báo cắt
// cụt hiện ở ô riêng (draft-warning) — sự kiện bộ nhớ chỉ ghi vào
// draft-status nên không ghi đè cảnh báo (lỗi 4 đợt v0.2.2).
function handleDraftEvent(event, number, state) {
  if (event.delta) {
    state.finalText += event.delta;
    $("draft-text").value = state.finalText;
    $("draft-text").scrollTop = $("draft-text").scrollHeight;
  } else if (event.note) {
    $("draft-status").textContent = event.note;
  } else if (event.warning) {
    warningForChapter = number;
    warningText = event.warning;
    $("draft-warning").textContent = event.warning;
  } else if (event.memory) {
    $("draft-status").textContent = `Đã cập nhật bộ nhớ chương ${number}.`;
    // Tóm tắt có mâu thuẫn với chương trước thì hiện cảnh báo vàng
    // kèm nội dung (mục 2 đợt v0.3.1). Sự kiện memory đã trả kèm
    // mau_thuan_phat_hien trong payload (model ChapterSummary).
    showMemoryWarning(event.memory);
  } else if (event.memory_skipped) {
    $("draft-status").textContent = event.memory_skipped;
  } else if (event.memory_error) {
    $("draft-status").textContent = `Chương đã lưu, nhưng cập nhật bộ nhớ lỗi: ${event.memory_error}`;
  } else if (event.done) {
    state.finalText = event.done.text;
    $("draft-text").value = state.finalText;
    $("draft-meta").textContent =
      `Xong chương ${number}: ${event.done.word_count} từ (mục tiêu ` +
      `${event.done.target_words}, ${event.done.in_range ? "đạt" : "lệch"} ` +
      `±10%${event.done.repaired ? ", đã tự sửa độ dài 1 lần" : ""}). Đã lưu.`;
    $("draft-status").textContent = "";
  } else if (event.error) {
    throw new Error(event.error);
  }
}

$("btn-beats").addEventListener("click", async () => {
  if (!currentProject) return;
  const btn = $("btn-beats");
  btn.disabled = true; btn.textContent = "Đang chia cảnh...";
  try {
    currentBeats = await api(`/api/projects/${currentProject.id}/chapters/${currentChapter}/beats`, "POST");
    renderBeats(currentBeats);
  } catch (e) { alert(e.message); }
  finally { btn.disabled = false; btn.textContent = "Tạo beat sheet"; }
});

async function writeChapter(number) {
  if (!currentProject) return;
  if (!currentBeats) {
    try {
      currentBeats = await api(`/api/projects/${currentProject.id}/chapters/${number}/beats`, "POST");
      renderBeats(currentBeats);
    } catch (e) { alert(e.message); return; }
  }
  const btn = $("btn-draft");
  btn.disabled = true; btn.textContent = "Đang viết...";
  $("btn-next").disabled = true;
  $("draft-text").value = "";
  $("draft-meta").textContent = "";
  $("draft-status").textContent = "";
  $("draft-warning").textContent = "";
  $("memory-warning").textContent = "";
  // Viết lại chương: cảnh báo cũ hết hiệu lực, luồng mới có bị cắt
  // thì sự kiện warning sẽ ghi lại.
  warningForChapter = null;
  warningText = "";
  try {
    const res = await fetch(`/api/projects/${currentProject.id}/chapters/${number}/draft`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ beats: currentBeats }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || `Lỗi HTTP ${res.status}`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    const draftState = { finalText: "" };
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop();
      for (const part of parts) {
        if (!part.startsWith("data:")) continue;
        const event = JSON.parse(part.slice(5).trim());
        handleDraftEvent(event, number, draftState);
      }
    }
    await loadProject(currentProject.id);
    $("sel-chapter").value = String(number);
    currentChapter = number;
    await loadChapterView();
  } catch (e) {
    alert(e.message);
  } finally {
    btn.disabled = false; btn.textContent = "Viết chương này";
    $("btn-next").disabled = false;
  }
}

$("btn-draft").addEventListener("click", () => writeChapter(currentChapter));

$("btn-next").addEventListener("click", async () => {
  if (!currentProject) return;
  const written = new Set((currentProject.chapters || []).map((c) => c.number));
  let next = null;
  for (let n = 1; n <= currentProject.chapters_target; n++) {
    if (!written.has(n)) { next = n; break; }
  }
  if (next === null) { alert("Đã viết hết các chương trong outline."); return; }
  $("sel-chapter").value = String(next);
  currentChapter = next;
  currentBeats = null;
  await loadChapterView();
  await writeChapter(next);
});

// --- Helpers cho nút gây tải lại truyện ---
// Nội dung chương đã lưu trên server — so với ô chương để biết có nội
// dung chưa lưu không (dùng trước khi bấm nút gây tải lại truyện).
function savedChapterContent() {
  if (!currentProject) return null;
  const ch = (currentProject.chapters || [])
    .find((c) => c.number === currentChapter);
  return ch ? ch.content || "" : null;
}

function hasUnsavedChanges() {
  const saved = savedChapterContent();
  if (saved === null) return $("draft-text").value.trim() !== "";
  return $("draft-text").value !== saved;
}

// --- Biên tập ---
$("btn-edit").addEventListener("click", async () => {
  if (!currentProject) return;
  const btn = $("btn-edit");
  btn.disabled = true; btn.textContent = "Đang biên tập...";
  try {
    const report = await api(`/api/projects/${currentProject.id}/chapters/${currentChapter}/edit`, "POST");
    editedText = report.ban_sua;
    // Bản sửa ngắn bất thường so với bản gốc (dưới một nửa) thì không
    // tự điền vào ô chương: thường là AI đã cắt mất nội dung.
    const originalWords = $("draft-text").value.split(/\s+/).filter(Boolean).length;
    const revisedWords = (report.ban_sua || "").split(/\s+/).filter(Boolean).length;
    const tooShort = report.van_de.length > 0 && originalWords >= 20
      && revisedWords * 2 < originalWords;
    $("edit-view").innerHTML =
      `<p><b>${report.van_de.length ? `Tìm thấy ${report.van_de.length} vấn đề:` : "Không tìm thấy vấn đề gì."}</b> ${esc(report.tom_tat_sua)}</p>` +
      report.van_de.map((v) =>
        `<div class="chapter"><b>[${esc(v.loai)}]</b> ${esc(v.mo_ta)}<br>` +
        (v.vi_tri ? `<i>${esc(v.vi_tri)}</i>` : "") + `</div>`).join("") +
      (tooShort
        ? `<p class="hint">Bản sửa quá ngắn so với bản gốc (${revisedWords} từ so với ${originalWords} từ) — có thể AI đã cắt mất nội dung nên không tự điền vào ô chương. Hãy bấm "Biên tập chương" lại hoặc sửa tay trong ô chương.</p>`
        : `<p class="hint">Bản sửa ở bên dưới (đã sửa trong ô chương). Bấm "Áp dụng bản sửa" để lưu thành bản mới.</p>`);
    if (report.van_de.length && !tooShort) {
      $("draft-text").value = report.ban_sua;
      filledText = report.ban_sua;
      $("btn-apply-edit").classList.remove("hidden");
    } else if (tooShort) {
      // Không tự điền, nhưng vẫn hiện nút Áp dụng: người dùng sửa tay
      // trong ô chương rồi bấm áp dụng (gửi force=true).
      filledText = $("draft-text").value;
      $("btn-apply-edit").classList.remove("hidden");
    } else {
      editedText = null;
      filledText = null;
    }
  } catch (e) { alert(e.message); }
  finally { btn.disabled = false; btn.textContent = "Biên tập chương"; }
});

$("btn-apply-edit").addEventListener("click", async () => {
  if (!currentProject || editedText === null) return;
  // Lưu số chương TRƯỚC khi gọi loadProject: loadProject đặt lại
  // currentChapter thành chương đầu chưa viết, nếu đọc lại sau đó thì
  // nhảy sang chương khác với ô chương rỗng (lỗi mục 1 đợt v0.3.1).
  const n = currentChapter;
  // Người dùng đã sửa tay trong ô chương (nội dung khác với lúc vừa
  // điền) thì gửi force=true để server cho lưu dù bản sửa ngắn.
  const content = $("draft-text").value;
  const force = filledText !== null && content !== filledText;
  // Bản sửa quá ngắn nên không tự điền (filledText vẫn là bản gốc,
  // khác bản sửa editedText): người dùng bấm áp dụng mà chưa sửa gì
  // trong ô chương thì không có gì để lưu — chặn để không tạo thêm
  // một phiên bản giống hệt bản gốc (server vẫn lưu vì nội dung bằng
  // bản gốc nên không bị chặn "quá ngắn").
  if (filledText !== null && editedText !== null
      && content === filledText && content !== editedText) {
    alert("Bản sửa của AI quá ngắn nên chưa được điền vào ô chương. "
      + "Hãy sửa tay trong ô chương rồi bấm áp dụng, hoặc bấm "
      + "\"Biên tập chương\" lại.");
    return;
  }
  try {
    const res = await api(`/api/projects/${currentProject.id}/chapters/${currentChapter}/apply-edit`, "POST", {
      content,
      force,
    });
    alert(`Đã lưu bản sửa (${res.word_count} từ) thành phiên bản mới.`);
    $("btn-apply-edit").classList.add("hidden");
    editedText = null;
    filledText = null;
    await loadProject(currentProject.id);
    currentChapter = n;
    $("sel-chapter").value = String(n);
    await loadChapterView();
  } catch (e) { alert(e.message); }
});

// --- Cập nhật lại bộ nhớ ---
// Dùng sau khi sửa tay nội dung chương hoặc áp dụng bản sửa: tóm tắt cũ
// không còn khớp nội dung chương nữa, chạy lại tóm tắt cho bản mới nhất.
$("btn-refresh-memory").addEventListener("click", async () => {
  if (!currentProject) return;
  // Nội dung trong ô chương chưa lưu sẽ mất khi tải lại truyện — hỏi
  // trước để người dùng kịp bấm "Lưu bản sửa tay" (mục 1 đợt v0.3.1).
  if (hasUnsavedChanges()
      && !confirm("Nội dung trong ô chương chưa được lưu — cập nhật bộ nhớ sẽ tải lại truyện và làm mất nội dung này. Bấm OK để tiếp tục, Hủy để quay lại bấm \"Lưu bản sửa tay\" trước.")) {
    return;
  }
  // Lưu số chương TRƯỚC khi gọi loadProject (xem nút Áp dụng bản sửa).
  const n = currentChapter;
  const btn = $("btn-refresh-memory");
  btn.disabled = true; btn.textContent = "Đang cập nhật bộ nhớ...";
  try {
    const summary = await api(`/api/projects/${currentProject.id}/chapters/${n}/refresh-memory`, "POST");
    await loadProject(currentProject.id);
    currentChapter = n;
    $("sel-chapter").value = String(n);
    await loadChapterView();
    // Tóm tắt mới có mâu thuẫn thì hiện cảnh báo vàng (mục 2 đợt
    // v0.3.1) — loadChapterView đã hiện theo tóm tắt vừa tải, gọi
    // thêm cho chắc với đúng tóm tắt vừa trả về.
    showMemoryWarning(summary);
    // Tóm tắt các chương sau dựa trên tóm tắt cũ của chương này nên
    // có thể đã lỗi thời — cảnh báo, KHÔNG tự chạy lại hàng loạt vì
    // mỗi lần chạy tốn một lượt gọi API (mục 1 đợt v0.3.1).
    const later = (currentProject.chapters || [])
      .map((c) => c.number).filter((num) => num > n);
    $("draft-status").textContent =
      `Đã cập nhật lại bộ nhớ chương ${n}.` +
      (later.length
        ? ` Lưu ý: tóm tắt các chương sau (${later.join(", ")}) có thể đã lỗi thời vì dựa trên tóm tắt cũ của chương này — bấm "Cập nhật lại bộ nhớ" cho từng chương sau nếu cần.`
        : "");
  } catch (e) { alert(e.message); }
  finally { btn.disabled = false; btn.textContent = "Cập nhật lại bộ nhớ"; }
});

// --- Lưu bản sửa tay ---
// Lưu nội dung người dùng tự sửa trong ô chương thành bản mới — dùng
// sau khi sửa tay (không qua "Biên tập chương") hoặc khi bản sửa của
// AI quá ngắn nên không tự điền. Gửi force=true vì người dùng đã chủ
// động xác nhận lưu nội dung trong ô.
$("btn-save-manual").addEventListener("click", async () => {
  if (!currentProject) return;
  const n = currentChapter;
  const content = $("draft-text").value;
  if (!content.trim()) {
    alert("Ô chương đang trống, không có gì để lưu.");
    return;
  }
  const btn = $("btn-save-manual");
  btn.disabled = true; btn.textContent = "Đang lưu...";
  try {
    const res = await api(`/api/projects/${currentProject.id}/chapters/${n}/apply-edit`, "POST", {
      content,
      force: true,
    });
    $("draft-status").textContent =
      `Đã lưu bản sửa tay (${res.word_count} từ) thành phiên bản mới. ` +
      `Nội dung chương đã đổi — bấm "Cập nhật lại bộ nhớ" để tóm tắt khớp với nội dung mới.`;
    editedText = null;
    filledText = null;
    await loadProject(currentProject.id);
    currentChapter = n;
    $("sel-chapter").value = String(n);
    await loadChapterView();
  } catch (e) { alert(e.message); }
  finally { btn.disabled = false; btn.textContent = "Lưu bản sửa tay"; }
});

// --- Đổi giọng văn ---
$("btn-voice").addEventListener("click", async () => {
  if (!currentProject) return;
  const voice = $("f-newvoice").value.trim();
  if (!voice) { alert("Nhập giọng văn mới trước đã."); return; }
  try {
    await api(`/api/projects/${currentProject.id}/voice`, "PUT", { voice });
    $("p-giongvan").value = voice;
    alert(`Đã đổi giọng văn thành "${voice}". Các chương viết mới/viết lại sẽ dùng giọng này.`);
  } catch (e) { alert(e.message); }
});

// --- Xuất file ---
function downloadExport(format) {
  if (!currentProject) return;
  const a = document.createElement("a");
  a.href = `/api/projects/${currentProject.id}/export?format=${format}`;
  a.click();
}
$("btn-export-md").addEventListener("click", () => downloadExport("md"));
$("btn-export-docx").addEventListener("click", () => downloadExport("docx"));

// --- Cài đặt ---
async function loadSettings() {
  const s = await api("/api/settings");
  $("s-provider").value = s.provider || "gemini";
  $("s-gemini-model").value = s.gemini_model || "";
  $("s-deepseek-model").value = s.deepseek_model || "";
  $("s-temp").value = s.temperature || "0.7";
  $("s-gemini-has").textContent = s.has_key.gemini ? "đã lưu key" : "chưa có key";
  $("s-deepseek-has").textContent = s.has_key.deepseek ? "đã lưu key" : "chưa có key";
}

$("btn-save-settings").addEventListener("click", async () => {
  const msg = $("settings-msg");
  msg.textContent = "Đang lưu...";
  try {
    await api("/api/settings", "POST", {
      provider: $("s-provider").value,
      gemini_api_key: $("s-gemini-key").value,
      deepseek_api_key: $("s-deepseek-key").value,
      gemini_model: $("s-gemini-model").value,
      deepseek_model: $("s-deepseek-model").value,
      temperature: $("s-temp").value,
    });
    $("s-gemini-key").value = "";
    $("s-deepseek-key").value = "";
    msg.textContent = "Đã lưu.";
    await loadSettings();
  } catch (e) {
    msg.textContent = e.message;
  }
});

$("btn-test-key").addEventListener("click", async () => {
  const msg = $("settings-msg");
  msg.textContent = "Đang kiểm tra key...";
  try {
    const res = await api("/api/settings/test-key", "POST", {
      provider: $("s-provider").value,
    });
    msg.textContent = res.message;
  } catch (e) {
    msg.textContent = e.message;
  }
});

refreshProjectList();
loadSettings();
