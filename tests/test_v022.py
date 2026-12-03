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


async def main() -> None:
    test_bug0_env_fallback()
    await test_bug1_apply_edit_keeps_memory()
    print("\nTất cả test v0.2.2 đều đạt.")


if __name__ == "__main__":
    asyncio.run(main())
