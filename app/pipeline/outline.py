"""Bước 3 — Outline: từ premise tạo danh sách chương (JSON)."""
from __future__ import annotations

import json

from ..llm.base import LLMClient
from ..models import Outline, Premise
from .jsoncall import call_json
from .prompts import load_prompt, render

_TEMPLATE = load_prompt("outline")


async def run_outline(client: LLMClient, db_path: str | None,
                      project_id: int, premise: Premise, genre: str,
                      chapters_target: int, target_words: int) -> Outline:
    user = render(
        _TEMPLATE,
        premise_json=json.dumps(premise.model_dump(), ensure_ascii=False),
        the_loai=genre,
        tong_so_chuong=str(chapters_target),
        so_tu_moi_chuong=str(target_words))
    return await call_json(client, user, Outline, db_path, project_id,
                           "outline")
