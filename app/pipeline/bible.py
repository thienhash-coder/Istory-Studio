"""Bước 2 — Story Bible: nhân vật, bối cảnh, quy tắc thế giới (JSON)."""
from __future__ import annotations

import json

from ..llm.base import LLMClient
from ..models import Bible, Outline, Premise
from .jsoncall import call_json
from .prompts import load_prompt, render

_TEMPLATE = load_prompt("bible")


async def run_bible(client: LLMClient, db_path: str | None,
                    project_id: int, premise: Premise, outline: Outline,
                    genre: str) -> Bible:
    user = render(
        _TEMPLATE,
        premise_json=json.dumps(premise.model_dump(), ensure_ascii=False),
        outline_json=json.dumps(outline.model_dump(), ensure_ascii=False),
        the_loai=genre)
    return await call_json(client, user, Bible, db_path, project_id,
                           "bible")
