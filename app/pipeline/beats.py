"""Bước 4 — Beat sheet: chia một chương thành 5-10 cảnh."""
from __future__ import annotations

import json

from ..llm.base import LLMClient
from ..models import BeatSheet, ChapterOutlineItem, Premise
from .jsoncall import call_json
from .prompts import load_prompt, render

_TEMPLATE = load_prompt("beats")


async def run_beats(client: LLMClient, db_path: str | None,
                    project_id: int, premise: Premise,
                    chapter: ChapterOutlineItem) -> BeatSheet:
    user = render(
        _TEMPLATE,
        premise_json=json.dumps(premise.model_dump(), ensure_ascii=False),
        chuong_json=json.dumps(chapter.model_dump(), ensure_ascii=False))
    return await call_json(client, user, BeatSheet, db_path, project_id,
                           f"beats_chuong_{chapter.so_chuong}")
