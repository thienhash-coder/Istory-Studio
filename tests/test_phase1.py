"""Test Giai đoạn 1 — chạy offline với client giả (không gọi API thật).

Client giả nằm TRONG FILE TEST NÀY, không có trong code app — code app
chỉ chứa client thật (Gemini/DeepSeek). Chạy:
    python tests/test_phase1.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Trỏ settings/db sang file tạm để không làm bẩn thư mục tool.
TMPDIR = tempfile.mkdtemp()
os.environ["ISTORY_SETTINGS_FILE"] = os.path.join(TMPDIR, "settings.json")
os.environ["ISTORY_DB_PATH"] = os.path.join(TMPDIR, "truyen.db")

from app import config, db  # noqa: E402
from app.llm.base import LLMResult  # noqa: E402
from app.models import BeatSheet, Outline, Premise  # noqa: E402
from app.pipeline import beats as beats_mod  # noqa: E402
from app.pipeline import draft as draft_mod  # noqa: E402
from app.pipeline import outline as outline_mod  # noqa: E402
from app.pipeline import premise as premise_mod  # noqa: E402
from app.pipeline.prompts import load_prompt, render  # noqa: E402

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


class FakeClient:
    """Client giả: generate() trả JSON/text đã chuẩn bị sẵn, stream()
    đẩy từng mảnh chữ. Trả JSON sai ở lần gọi đầu tiên khi cờ
    fail_first_json bật (để test đường tự sửa JSON)."""

    provider = "fake"
    model = "fake-model"

    def __init__(self):
        self.fail_first_json = False
        self.json_calls = 0

    async def generate(self, system, user, expect_json=False,
                       temperature=0.7):
        if expect_json:
            self.json_calls += 1
            if self.fail_first_json and self.json_calls == 1:
                return LLMResult(text="{ sai json,,", prompt_tokens=10,
                                 completion_tokens=5, model=self.model)
            if "beat" in user.lower():
                return LLMResult(text=json.dumps(FAKE_BEATS,
                                                 ensure_ascii=False),
                                 prompt_tokens=120, completion_tokens=90,
                                 model=self.model)
            if "outline" in user.lower():
                return LLMResult(text=json.dumps(FAKE_OUTLINE,
                                                 ensure_ascii=False),
                                 prompt_tokens=110, completion_tokens=90,
                                 model=self.model)
            return LLMResult(text=json.dumps(FAKE_PREMISE,
                                             ensure_ascii=False),
                             prompt_tokens=100, completion_tokens=80,
                             model=self.model)
        return LLMResult(text="ok", prompt_tokens=5, completion_tokens=2,
                         model=self.model)

    async def generate_stream(self, system, user, temperature=0.7):
        # Bản nháp ngắn (20 từ) để ép đường tự sửa độ dài; lần sửa trả
        # bản dài 60 từ. Phân biệt bằng chữ "LỆCH MỤC TIÊU" trong prompt.
        if "LỆCH MỤC TIÊU" in user:
            text = " ".join(["chữ"] * 60)
        else:
            text = " ".join(["chữ"] * 20)
        for i in range(0, len(text), 10):
            yield {"delta": text[i:i + 10]}
        yield {"usage": {"prompt_tokens": 50, "completion_tokens": 30}}


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'OK' if cond else 'FAIL'}] {name} {detail}")
    assert cond, f"{name} {detail}"


async def main() -> None:
    db.init_db(config.DB_PATH)

    # 1. Prompt template render đủ biến, không còn {{}} sót.
    for name, variables in [
            ("premise", {"y_tuong": "x", "the_loai": "thiếu nhi",
                         "giong_van": "hài hước", "do_dai": "truyện ngắn"}),
            ("outline", {"premise_json": "{}", "the_loai": "thiếu nhi",
                         "tong_so_chuong": "3", "so_tu_moi_chuong": "2000"}),
            ("beats", {"premise_json": "{}", "chuong_json": "{}"}),
            ("draft_chapter", {"premise_json": "{}", "chuong_json": "{}",
                               "beats_json": "{}", "so_tu_muc_tieu": "2000",
                               "bible_json": "", "tom_tat_truoc": "",
                               "outline_cac_chuong_sau": "[]"})]:
        text = render(load_prompt(name), **variables)
        check(f"prompt {name} render đủ biến", "{{" not in text)

    # 2. Tạo project + chạy premise → outline → beats.
    client = FakeClient()
    project_id = db.create_project(config.DB_PATH, "Gô và Vàng",
                                   "Gà trống bị cáo bắt, chó vàng đi cứu",
                                   "thiếu nhi", "hài hước", "ngan", 60, 3,
                                   "fake")
    premise = await premise_mod.run_premise(
        client, config.DB_PATH, project_id, "ý tưởng", "thiếu nhi",
        "hài hước", "ngan")
    check("premise validate Pydantic",
          isinstance(premise, Premise) and premise.logline.startswith("Gà"))
    db.update_project_json(config.DB_PATH, project_id, "premise_json",
                           premise.model_dump())

    outline = await outline_mod.run_outline(
        client, config.DB_PATH, project_id, premise, "thiếu nhi", 3, 60)
    check("outline 3 chương", isinstance(outline, Outline)
          and len(outline.chapters) == 3)
    db.update_project_json(config.DB_PATH, project_id, "outline_json",
                           outline.model_dump())

    sheet = await beats_mod.run_beats(client, config.DB_PATH, project_id,
                                      premise, outline.chapters[0])
    check("beats 5 cảnh", isinstance(sheet, BeatSheet)
          and len(sheet.canh) == 5)

    # 3. JSON sai định dạng lần đầu → tự sửa, gọi lại thành công.
    client2 = FakeClient()
    client2.fail_first_json = True
    premise2 = await premise_mod.run_premise(
        client2, config.DB_PATH, project_id, "ý tưởng", "thiếu nhi",
        "hài hước", "ngan")
    check("JSON sai lần 1 tự sửa ở lần 2",
          isinstance(premise2, Premise) and client2.json_calls == 2)

    # 4. Viết chương 1 (streaming): bản nháp 20 từ lệch mục tiêu 60 từ
    # → tự sửa độ dài 1 lần, bản cuối 60 từ, đạt ±10%.
    events = []
    async for event in draft_mod.draft_chapter_stream(
            client, config.DB_PATH, project_id, premise,
            outline.chapters[0], sheet, target_words=60):
        events.append(event)
    done = [e["done"] for e in events if "done" in e][0]
    notes = [e for e in events if "note" in e]
    check("draft streaming có chữ", any("delta" in e for e in events))
    check("draft tự sửa độ dài khi lệch", len(notes) == 1 and done["repaired"])
    check("draft cuối đạt ±10% mục tiêu",
          done["in_range"] and done["word_count"] == 60,
          f"({done['word_count']} từ)")
    chapter_id = db.save_chapter(config.DB_PATH, project_id, 1,
                                 outline.chapters[0].tieu_de, "{}",
                                 done["text"], done["word_count"])
    saved = db.get_chapter(config.DB_PATH, project_id, 1)
    check("chương 1 lưu vào SQLite",
          saved is not None and saved["id"] == chapter_id
          and saved["word_count"] == 60)

    # 5. Log token + chi phí.
    logs = db.get_token_logs(config.DB_PATH, project_id)
    check("log token ghi đủ các bước", len(logs) >= 5,
          f"({len(logs)} dòng)")
    check("tổng chi phí tính được",
          db.total_cost(config.DB_PATH, project_id) >= 0)

    # 6. Đếm từ tiếng Việt.
    check("count_words", draft_mod.count_words("Gô gáy vang cả làng") == 5)

    print("\nTất cả test Giai đoạn 1 đều đạt.")


if __name__ == "__main__":
    asyncio.run(main())
