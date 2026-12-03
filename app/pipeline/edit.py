"""Bước 7 — Biên tập: kiểm tra mâu thuẫn, lặp từ, lệch giọng văn rồi
viết lại nếu cần (JSON: danh sách vấn đề + toàn bộ bản sửa)."""
from __future__ import annotations

import json

from ..llm.base import LLMClient
from ..models import Bible, ChapterOutlineItem, EditReport
from .jsoncall import call_json
from .prompts import load_prompt, render

_TEMPLATE = load_prompt("edit")


async def run_edit(client: LLMClient, db_path: str | None,
                   project_id: int, bible: Bible | None,
                   previous_context: str, chapter: ChapterOutlineItem,
                   chapter_content: str) -> EditReport:
    user = render(
        _TEMPLATE,
        bible_json=(json.dumps(bible.model_dump(), ensure_ascii=False)
                    if bible else "(chưa có bible)"),
        tom_tat_truoc=previous_context or "(chương đầu tiên, chưa có chương trước)",
        chuong_json=json.dumps(chapter.model_dump(), ensure_ascii=False),
        noi_dung_chuong=chapter_content)
    return await call_json(client, user, EditReport, db_path, project_id,
                           f"edit_chuong_{chapter.so_chuong}")
