"""Test Giai đoạn 2 — chạy offline với client giả (không gọi API thật).

Kiểm tra: bible, bộ nhớ nhiều chương (tóm tắt + viết chương sau dùng
tóm tắt chương trước), biên tập, đổi giọng văn, lịch sử phiên bản,
xuất .md/.docx, nâng cấp DB v0.1 lên v0.2. Chạy:
    python tests/test_phase2.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TMPDIR = tempfile.mkdtemp()
os.environ["ISTORY_SETTINGS_FILE"] = os.path.join(TMPDIR, "settings.json")
os.environ["ISTORY_DB_PATH"] = os.path.join(TMPDIR, "truyen.db")

from app import config, db, exporter  # noqa: E402
from app.llm.base import LLMResult  # noqa: E402
from app.models import (  # noqa: E402
    Bible, ChapterSummary, EditReport, Outline, Premise)
from app.pipeline import bible as bible_mod  # noqa: E402
from app.pipeline import draft as draft_mod  # noqa: E402
from app.pipeline import edit as edit_mod  # noqa: E402
from app.pipeline import memory as memory_mod  # noqa: E402
from app.pipeline import outline as outline_mod  # noqa: E402
from app.pipeline import premise as premise_mod  # noqa: E402

FAKE_PREMISE = {
    "logline": "Gà trống Gô bị cáo bắt đi lúc nửa đêm, chó vàng Vàng phải vượt nỗi sợ để cứu bạn.",
    "chu_de": "Tình bạn và lòng dũng cảm",
    "giong_van": "hài hước, ấm áp",
    "ngoi_ke": "ngôi thứ ba",
    "tom_tat": "Gô kiêu ngạo, Vàng lười biếng. Cáo bắt Gô đi, Vàng lần theo dấu vết để cứu bạn.",
}
FAKE_OUTLINE = {
    "tong_so_chuong": 3,
    "chapters": [
        {"so_chuong": 1, "tieu_de": "Tiếng gáy lúc rạng sáng",
         "muc_tieu": "Giới thiệu Gô và Vàng",
         "xung_dot": "Gô chê Vàng lười, Vàng giận",
         "dien_bien": ["Gô gáy đánh thức cả làng", "Vàng ngủ gật khi trực",
                       "Hai bạn cãi nhau"],
         "ket_chuong": "Đêm xuống, bóng cáo lướt qua hàng rào."},
        {"so_chuong": 2, "tieu_de": "Nửa đêm",
         "muc_tieu": "Cáo bắt Gô", "xung_dot": "Vàng ngủ say, cáo lẻn vào",
         "dien_bien": ["Cáo rình từ bụi tre", "Gô bị tha đi",
                       "Vàng tỉnh dậy thấy chuồng trống"],
         "ket_chuong": "Vàng ngửi thấy mùi cáo còn vương trên cỏ."},
        {"so_chuong": 3, "tieu_de": "Đoàn tụ",
         "muc_tieu": "Cứu Gô về", "xung_dot": "Đối mặt cáo trong hang",
         "dien_bien": ["Vàng lần theo dấu vết", "Gô gáy làm cáo giật mình",
                       "Cả hai chạy về làng"],
         "ket_chuong": "Bình minh lên, Gô gáy, Vàng sủa vang."},
    ],
}
FAKE_BEATS = {
    "chuong": 1, "tieu_de_chuong": "Tiếng gáy lúc rạng sáng",
    "canh": [
        {"so_canh": i, "tieu_de": f"Cảnh {i}", "muc_tieu": f"Mục tiêu {i}",
         "dien_bien": f"Diễn biến cảnh {i}.", "nhan_vat": ["Gô", "Vàng"]}
        for i in range(1, 6)
    ],
}
FAKE_BIBLE = {
    "nhan_vat": [
        {"ten": "Gô", "vai_tro": "nhân vật chính",
         "tinh_cach": "Kiêu ngạo nhưng tốt bụng",
         "muc_tieu": "Được cả làng công nhận",
         "cach_noi": "Nói to, dùng từ khoe khoang", "ghi_chu": "Gà trống đỏ"},
        {"ten": "Vàng", "vai_tro": "nhân vật chính",
         "tinh_cach": "Lười biếng nhưng trung thành",
         "muc_tieu": "Được ngủ yên",
         "cach_noi": "Nói ngắn, ngáp dài", "ghi_chu": "Chó vàng hay ngủ gật"},
        {"ten": "Cáo", "vai_tro": "phản diện",
         "tinh_cach": "Ranh mãnh, kiên nhẫn",
         "muc_tieu": "Bắt được Gô",
         "cach_noi": "Nói nhỏ, ngọt ngào", "ghi_chu": ""},
    ],
    "boi_canh": "Làng quê Việt Nam, sân nhà bà Tư",
    "quy_tac_the_gioi": ["Cáo chỉ ra ngoài vào ban đêm",
                         "Gô gáy đúng lúc mặt trời mọc"],
    "phong_cach_ke": "Hài hước, ấm áp",
}
FAKE_SUMMARY = {
    "chuong": 1,
    "tom_tat": "Gô gáy đánh thức cả làng, cãi nhau với Vàng rồi đêm xuống cáo lướt qua hàng rào.",
    "su_kien_chinh": ["Gô gáy lúc rạng sáng", "Gô và Vàng cãi nhau"],
    "trang_thai_nhan_vat": [
        {"ten": "Gô", "trang_thai": "Đang giận Vàng, ngủ trong chuồng"},
        {"ten": "Vàng", "trang_thai": "Đang giận Gô, trực đêm ngoài sân"}],
    "tinh_tiet": [
        {"noi_dung": "Bóng cáo lướt qua hàng rào", "trang_thai": "da_gieo"}],
}
FAKE_EDIT = {
    "van_de": [
        {"loai": "lap_tu", "mo_ta": "Cụm 'bỗng nhiên' lặp 3 lần",
         "vi_tri": "Đoạn Vàng tỉnh dậy"},
        {"loai": "mau_thuan", "mo_ta": "Vàng sợ nước ở chương 1 nhưng bơi qua sông",
         "vi_tri": "Đoạn qua sông"}],
    "ban_sua": " ".join(["chữ"] * 55),
    "tom_tat_sua": "Bỏ 2 lần 'bỗng nhiên', sửa Vàng lội qua chỗ cạn thay vì bơi.",
}


class FakeClient:
    """Client giả: generate() trả JSON đã chuẩn bị, stream() đẩy chữ."""

    provider = "fake"
    model = "fake-model"

    def __init__(self):
        self.last_stream_user = ""

    async def generate(self, system, user, expect_json=False,
                       temperature=0.7):
        text = user.lower()
        # Thứ tự này quan trọng: prompt đã render chứa cả JSON của các
        # bước khác (vd prompt bible chứa nguyên outline_json nên có
        # "tong_so_chuong"), nên phải đối chiếu theo câu mở đầu riêng
        # của từng bước — "lập story bible", "lập outline" — rồi mới
        # tới các dấu hiệu khác ("beat", "tóm tắt chương").
        if "biên tập" in text:
            payload = FAKE_EDIT
        elif "lập story bible" in text:
            payload = FAKE_BIBLE
        elif "lập outline" in text:
            payload = FAKE_OUTLINE
        elif "beat" in text:
            payload = FAKE_BEATS
        elif "tóm tắt chương" in text:
            payload = FAKE_SUMMARY
        elif "nhan_vat" in text:
            payload = FAKE_BIBLE
        else:
            payload = FAKE_PREMISE
        return LLMResult(text=json.dumps(payload, ensure_ascii=False),
                         prompt_tokens=100, completion_tokens=80,
                         model=self.model)

    async def generate_stream(self, system, user, temperature=0.7):
        self.last_stream_user = user
        text = " ".join(["chữ"] * 60)
        for i in range(0, len(text), 10):
            yield {"delta": text[i:i + 10]}
        yield {"usage": {"prompt_tokens": 50, "completion_tokens": 30}}


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'OK' if cond else 'FAIL'}] {name} {detail}")
    assert cond, f"{name} {detail}"


async def main() -> None:
    db.init_db(config.DB_PATH)
    client = FakeClient()
    project_id = db.create_project(config.DB_PATH, "Gô và Vàng",
                                   "Gà trống bị cáo bắt, chó vàng đi cứu",
                                   "thiếu nhi", "hài hước", "ngan", 60, 3,
                                   "fake")
    premise = await premise_mod.run_premise(
        client, config.DB_PATH, project_id, "ý tưởng", "thiếu nhi",
        "hài hước", "ngan")
    db.update_project_json(config.DB_PATH, project_id, "premise_json",
                           premise.model_dump())
    outline = await outline_mod.run_outline(
        client, config.DB_PATH, project_id, premise, "thiếu nhi", 3, 60)
    db.update_project_json(config.DB_PATH, project_id, "outline_json",
                           outline.model_dump())

    # 1. Bible: 3 nhân vật, có Cáo phản diện, quy tắc thế giới.
    bible = await bible_mod.run_bible(client, config.DB_PATH, project_id,
                                      premise, outline, "thiếu nhi")
    check("bible validate Pydantic", isinstance(bible, Bible)
          and len(bible.nhan_vat) == 3)
    check("bible có quy tắc thế giới",
          len(bible.quy_tac_the_gioi) == 2)
    db.update_project_json(config.DB_PATH, project_id, "bible_json",
                           bible.model_dump())
    project = db.get_project(config.DB_PATH, project_id)
    check("bible lưu vào DB", "Gô" in (project["bible_json"] or ""))

    # 2. Viết chương 1 rồi tóm tắt bộ nhớ.
    from app.pipeline import beats as beats_mod  # noqa: E402
    sheet = await beats_mod.run_beats(client, config.DB_PATH, project_id,
                                      premise, outline.chapters[0])
    events = []
    async for event in draft_mod.draft_chapter_stream(
            client, config.DB_PATH, project_id, premise,
            outline.chapters[0], sheet, target_words=60,
            bible_json=json.dumps(bible.model_dump(), ensure_ascii=False),
            tom_tat_truoc=""):
        events.append(event)
    done = [e["done"] for e in events if "done" in e][0]
    check("draft chương 1 dùng bible",
          "Gô" in client.last_stream_user)
    db.save_chapter(config.DB_PATH, project_id, 1,
                    outline.chapters[0].tieu_de, "{}",
                    done["text"], done["word_count"])
    summary = await memory_mod.run_summary(
        client, config.DB_PATH, project_id, 1, done["text"], [])
    check("summary validate Pydantic",
          isinstance(summary, ChapterSummary)
          and summary.tinh_tiet[0].trang_thai == "da_gieo")
    db.save_chapter_summary(config.DB_PATH, project_id, 1,
                            summary.model_dump())
    summaries = db.get_summaries(config.DB_PATH, project_id)
    check("bộ nhớ đọc lại được", len(summaries) == 1)

    # 3. Viết chương 2: prompt phải chứa tóm tắt chương 1 + tình tiết
    # chưa giải quyết (bóng cáo).
    context = memory_mod.build_previous_context(summaries)
    check("context gộp tình tiết chưa giải quyết",
          "Bóng cáo lướt qua hàng rào" in context)
    events = []
    async for event in draft_mod.draft_chapter_stream(
            client, config.DB_PATH, project_id, premise,
            outline.chapters[1], sheet, target_words=60,
            bible_json=json.dumps(bible.model_dump(), ensure_ascii=False),
            tom_tat_truoc=context):
        events.append(event)
    check("draft chương 2 nhận tóm tắt chương trước",
          "Bóng cáo lướt qua hàng rào" in client.last_stream_user)

    # 4. Biên tập: tìm 2 vấn đề, bản sửa 55 từ.
    report = await edit_mod.run_edit(
        client, config.DB_PATH, project_id, bible, context,
        outline.chapters[0], done["text"])
    check("edit tìm được vấn đề", isinstance(report, EditReport)
          and len(report.van_de) == 2)
    check("edit có bản sửa", draft_mod.count_words(report.ban_sua) == 55)
    # Áp dụng bản sửa = lưu thành phiên bản mới.
    db.save_chapter(config.DB_PATH, project_id, 1,
                    outline.chapters[0].tieu_de, "{}",
                    report.ban_sua, 55)
    versions = db.list_chapter_versions(config.DB_PATH, project_id, 1)
    check("lịch sử phiên bản 2 bản",
          len(versions) == 2 and versions[0]["version"] == 2)

    # 5. Đổi giọng văn: premise cập nhật theo.
    db.update_project_voice(config.DB_PATH, project_id, "trầm lắng")
    premise2 = Premise.model_validate_json(
        db.get_project(config.DB_PATH, project_id)["premise_json"])
    premise2.giong_van = "trầm lắng"
    db.update_project_json(config.DB_PATH, project_id, "premise_json",
                           premise2.model_dump())
    check("đổi giọng văn lưu vào premise",
          Premise.model_validate_json(
              db.get_project(config.DB_PATH, project_id)["premise_json"])
          .giong_van == "trầm lắng")

    # 6. Xuất .md và .docx.
    project = db.get_project(config.DB_PATH, project_id)
    chapters = []
    seen: dict[int, dict] = {}
    for row in db.list_chapters(config.DB_PATH, project_id):
        seen.setdefault(row["number"], row)
    chapters = [seen[n] for n in sorted(seen)]
    md = exporter.build_markdown(project, chapters)
    check("xuất .md có tiêu đề + chương",
          "# Gô và Vàng" in md and "## Chương 1" in md)
    doc = exporter.build_docx(project, chapters)
    docx_path = os.path.join(TMPDIR, "test.docx")
    doc.save(docx_path)
    from docx import Document as DocxDocument  # noqa: E402
    reopened = DocxDocument(docx_path)
    texts = [p.text for p in reopened.paragraphs]
    check("xuất .docx đọc lại được",
          any("Chương 1" in t for t in texts)
          and any("Gô và Vàng" in t for t in texts))
    check("tên file xuất an toàn",
          exporter.export_filename(project, "md") == "Gô và Vàng.md")

    # 7. Nâng cấp DB v0.1 (không có cột bible_json/summary_json).
    old_db = os.path.join(TMPDIR, "old.db")
    conn = sqlite3.connect(old_db)
    conn.executescript(
        "CREATE TABLE projects (id INTEGER PRIMARY KEY, bible_json TEXT);"
        "CREATE TABLE chapters (id INTEGER PRIMARY KEY);"
        "CREATE TABLE token_logs (id INTEGER PRIMARY KEY);")
    # Giả lập DB v0.1: xóa cột mới rồi chạy init_db.
    conn.execute("ALTER TABLE projects DROP COLUMN bible_json")
    conn.commit()
    conn.close()
    db.init_db(old_db)
    conn = sqlite3.connect(old_db)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(projects)")}
    cols_ch = {r[1] for r in conn.execute("PRAGMA table_info(chapters)")}
    conn.close()
    check("DB v0.1 nâng cấp có bible_json", "bible_json" in cols)
    check("DB v0.1 nâng cấp có summary_json", "summary_json" in cols_ch)

    print("\nTất cả test Giai đoạn 2 đều đạt.")


if __name__ == "__main__":
    asyncio.run(main())
