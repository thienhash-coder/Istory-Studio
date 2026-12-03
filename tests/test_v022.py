"""Test đợt v0.2.2 — 8 lỗi theo review của Claude trên tag v0.2.1.

Chạy offline với client giả / httpx MockTransport (không gọi API thật).
Mỗi lỗi có một test tái hiện trước (FAIL khi chưa sửa, PASS sau khi sửa).
Chạy:
    python tests/test_v022.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TMPDIR = tempfile.mkdtemp()
os.environ["ISTORY_SETTINGS_FILE"] = os.path.join(TMPDIR, "settings.json")
os.environ["ISTORY_DB_PATH"] = os.path.join(TMPDIR, "truyen.db")

from app import config, db  # noqa: E402
from app.main import ApplyEditRequest, apply_edit  # noqa: E402
from app.models import ChapterSummary  # noqa: E402

FAKE_PREMISE = {
    "logline": "Gà trống Gô bị cáo bắt đi lúc nửa đêm.",
    "chu_de": "Tình bạn và lòng dũng cảm",
    "giong_van": "hài hước, ấm áp",
    "ngoi_ke": "ngôi thứ ba",
    "tom_tat": "Gô kiêu ngạo, Vàng lười biếng. Cáo bắt Gô đi.",
}
FAKE_OUTLINE = {
    "tong_so_chuong": 1,
    "chapters": [
        {"so_chuong": 1, "tieu_de": "Tiếng gáy lúc rạng sáng",
         "muc_tieu": "Giới thiệu Gô và Vàng",
         "xung_dot": "Gô chê Vàng lười, Vàng giận",
         "dien_bien": ["Gô gáy đánh thức cả làng", "Vàng ngủ gật khi trực",
                       "Hai bạn cãi nhau"],
         "ket_chuong": "Đêm xuống, bóng cáo lướt qua hàng rào."},
    ],
}
FAKE_SUMMARY = {
    "chuong": 1,
    "tom_tat": "Gô gáy đánh thức cả làng, cãi nhau với Vàng.",
    "su_kien_chinh": ["Gô gáy lúc rạng sáng"],
    "trang_thai_nhan_vat": [{"ten": "Gô", "trang_thai": "Đang giận Vàng"}],
    "tinh_tiet": [
        {"noi_dung": "Bóng cáo lướt qua hàng rào", "trang_thai": "da_gieo"}],
}
FAKE_EDIT = {
    "van_de": [{"loai": "lap_tu", "mo_ta": "Cụm 'bỗng nhiên' lặp 3 lần",
                "vi_tri": "Đoạn Vàng tỉnh dậy"}],
    "ban_sua": " ".join(["chữ"] * 55),
    "tom_tat_sua": "Bỏ 2 lần 'bỗng nhiên'.",
}


class CapturingEditClient:
    """Client giả ghi lại prompt rồi trả báo cáo biên tập mẫu."""

    provider = "fake"
    model = "fake-model"

    def __init__(self):
        self.last_user = ""

    async def generate(self, system, user, expect_json=False,
                       temperature=0.7):
        self.last_user = user
        from app.llm.base import LLMResult  # noqa: E402
        return LLMResult(text=json.dumps(FAKE_EDIT, ensure_ascii=False),
                         prompt_tokens=10, completion_tokens=5,
                         model=self.model)

    async def generate_stream(self, system, user, temperature=0.7):
        yield {"delta": ""}
        yield {"usage": {"prompt_tokens": 0, "completion_tokens": 0}}


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'OK' if cond else 'FAIL'}] {name} {detail}")
    assert cond, f"{name} {detail}"


def test_bug0_env_fallback() -> None:
    """Lỗi 0: TRUYEN_* phải làm dự phòng khi không có ISTORY_*."""
    os.environ.pop("ISTORY_GEMINI_API_KEY", None)
    os.environ["TRUYEN_GEMINI_API_KEY"] = "key-cu-v0.2"
    try:
        check("TRUYEN_* làm dự phòng khi không có ISTORY_*",
              config._value("gemini_api_key") == "key-cu-v0.2")
        os.environ["ISTORY_GEMINI_API_KEY"] = "key-moi"
        check("ISTORY_* ưu tiên hơn TRUYEN_*",
              config._value("gemini_api_key") == "key-moi")
    finally:
        os.environ.pop("ISTORY_GEMINI_API_KEY", None)
        os.environ.pop("TRUYEN_GEMINI_API_KEY", None)


async def test_bug1_apply_edit_keeps_memory() -> None:
    """Lỗi 1: áp dụng bản sửa xong, chương phải còn trong bộ nhớ."""
    db.init_db(config.DB_PATH)
    project_id = db.create_project(
        config.DB_PATH, "Gô và Vàng", "Gà trống bị cáo bắt",
        "thiếu nhi", "hài hước", "ngan", 60, 3, "fake")
    db.update_project_json(config.DB_PATH, project_id, "premise_json",
                           FAKE_PREMISE)
    db.update_project_json(config.DB_PATH, project_id, "outline_json",
                           FAKE_OUTLINE)
    original = " ".join(["chữ"] * 60)
    db.save_chapter(config.DB_PATH, project_id, 1, "Tiếng gáy lúc rạng sáng",
                    "{}", original, 60)
    db.save_chapter_summary(config.DB_PATH, project_id, 1, FAKE_SUMMARY)
    check("trước khi sửa: chương 1 có trong bộ nhớ",
          len(db.get_summaries(config.DB_PATH, project_id)) == 1)
    # Áp dụng bản sửa qua đúng endpoint trong main.py.
    revised = " ".join(["sửa"] * 55)
    result = apply_edit(project_id, 1, ApplyEditRequest(content=revised))
    check("apply_edit lưu thành version mới",
          result["chapter_id"] > 0 and result["word_count"] == 55)
    summaries = db.get_summaries(config.DB_PATH, project_id)
    check("sau khi áp dụng bản sửa: chương 1 vẫn còn trong bộ nhớ",
          len(summaries) == 1 and summaries[0]["chuong"] == 1
          and summaries[0]["tom_tat"] == FAKE_SUMMARY["tom_tat"])


def test_bug2_resolved_thread_not_open() -> None:
    """Lỗi 2: tình tiết đã giải quyết không được báo là chưa giải quyết."""
    summaries = [
        {"chuong": 1, "tom_tat": "Gô gáy, cãi nhau với Vàng.",
         "su_kien_chinh": [], "trang_thai_nhan_vat": [],
         "tinh_tiet": [{"noi_dung": "Bóng cáo lướt qua hàng rào",
                        "trang_thai": "da_gieo"}]},
        {"chuong": 2, "tom_tat": "Vàng đuổi theo cáo nhưng mất dấu.",
         "su_kien_chinh": [], "trang_thai_nhan_vat": [],
         "tinh_tiet": [
             {"noi_dung": "Bóng cáo lướt qua hàng rào",
              "trang_thai": "da_giai_quyet"},
             {"noi_dung": "Vàng mất dấu cáo ở bờ sông",
              "trang_thai": "da_gieo"}]},
    ]
    from app.pipeline import memory as memory_mod  # noqa: E402
    context = memory_mod.build_previous_context(summaries)
    check("tình tiết đã giải quyết không còn trong context",
          "Bóng cáo lướt qua hàng rào" not in context, f"({context!r})")
    check("tình tiết chưa giải quyết vẫn còn trong context",
          "Vàng mất dấu cáo ở bờ sông" in context)
    # Cùng một tình tiết gieo ở 2 chương thì chỉ liệt kê một lần.
    summaries2 = [
        {"chuong": 1, "tom_tat": "x", "su_kien_chinh": [],
         "trang_thai_nhan_vat": [],
         "tinh_tiet": [{"noi_dung": "Chiếc chuông bạc bí ẩn",
                        "trang_thai": "da_gieo"}]},
        {"chuong": 2, "tom_tat": "y", "su_kien_chinh": [],
         "trang_thai_nhan_vat": [],
         "tinh_tiet": [{"noi_dung": "Chiếc chuông bạc bí ẩn",
                        "trang_thai": "da_gieo"}]},
    ]
    context2 = memory_mod.build_previous_context(summaries2)
    check("tình tiết mở trùng nhau chỉ liệt kê một lần",
          context2.count("Chiếc chuông bạc bí ẩn") == 1)


async def test_bug3_edit_receives_premise() -> None:
    """Lỗi 3: prompt biên tập phải nhận được premise."""
    from app.models import ChapterOutlineItem, Premise  # noqa: E402
    from app.pipeline import edit as edit_mod  # noqa: E402
    from app.pipeline.prompts import load_prompt, render  # noqa: E402
    client = CapturingEditClient()
    premise = Premise(**FAKE_PREMISE)
    chapter = ChapterOutlineItem(**FAKE_OUTLINE["chapters"][0])
    report = await edit_mod.run_edit(
        client, config.DB_PATH, 1, None, "", chapter, "nội dung chương",
        premise=premise)
    check("biên tập vẫn trả báo cáo", report.ban_sua != "")
    check("prompt biên tập chứa logline premise",
          "Gà trống Gô bị cáo bắt" in client.last_user)
    check("prompt biên tập chứa chủ đề premise",
          "Tình bạn và lòng dũng cảm" in client.last_user)
    check("prompt biên tập chứa giọng văn premise",
          "hài hước, ấm áp" in client.last_user)
    text = render(load_prompt("edit"), bible_json="{}",
                  tom_tat_truoc="", chuong_json="{}",
                  noi_dung_chuong="x", premise_json="{}")
    check("prompt edit render đủ biến (kể cả premise)", "{{" not in text)


async def main() -> None:
    test_bug0_env_fallback()
    await test_bug1_apply_edit_keeps_memory()
    test_bug2_resolved_thread_not_open()
    await test_bug3_edit_receives_premise()
    print("\nTất cả test v0.2.2 đều đạt.")


if __name__ == "__main__":
    asyncio.run(main())
