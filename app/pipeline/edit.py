"""Bước 7 — Biên tập: kiểm tra mâu thuẫn, lặp từ, lệch giọng văn rồi
viết lại nếu cần (JSON: danh sách vấn đề + toàn bộ bản sửa)."""
from __future__ import annotations

import json

from ..llm.base import LLMClient
from ..models import Bible, ChapterOutlineItem, EditReport, Premise
from .jsoncall import call_json
from .prompts import load_prompt, render

_TEMPLATE = load_prompt("edit")


def _later_chapters_text(outline_later: list | None) -> str:
    """Danh sách outline các chương SAU chương hiện tại (mục 4 đợt
    v0.3.1): None = chưa cung cấp, [] = chương cuối, còn lại là JSON
    gồm số chương, tiêu đề, mục tiêu, xung đột, diễn biến chính."""
    if outline_later is None:
        return "(chưa cung cấp outline các chương sau)"
    if not outline_later:
        return "(không có chương sau — đây là chương cuối)"
    return json.dumps(
        [c.model_dump() for c in outline_later], ensure_ascii=False)


async def run_edit(client: LLMClient, db_path: str | None,
                   project_id: int, bible: Bible | None,
                   previous_context: str, chapter: ChapterOutlineItem,
                   chapter_content: str,
                   premise: Premise | None = None,
                   outline_later: list | None = None) -> EditReport:
    user = render(
        _TEMPLATE,
        premise_json=(json.dumps(premise.model_dump(), ensure_ascii=False)
                      if premise else "(chưa có premise)"),
        bible_json=(json.dumps(bible.model_dump(), ensure_ascii=False)
                    if bible else "(chưa có bible)"),
        tom_tat_truoc=previous_context or "(chương đầu tiên, chưa có chương trước)",
        chuong_json=json.dumps(chapter.model_dump(), ensure_ascii=False),
        noi_dung_chuong=chapter_content,
        outline_cac_chuong_sau=_later_chapters_text(outline_later))
    return await call_json(client, user, EditReport, db_path, project_id,
                           f"edit_chuong_{chapter.so_chuong}")
