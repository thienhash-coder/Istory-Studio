"""Đối chiếu outline với bible ngay sau khi tạo bible: gọi AI so sánh,
trả về danh sách mâu thuẫn (JSON). Người dùng sửa outline/bible rồi
chạy lại trước khi viết chương."""
from __future__ import annotations

import json

from ..llm.base import LLMClient
from ..models import Bible, CrossCheckReport, Outline, Premise
from .jsoncall import call_json
from .prompts import load_prompt, render

_TEMPLATE = load_prompt("crosscheck")


async def run_crosscheck(client: LLMClient, db_path: str | None,
                         project_id: int, premise: Premise,
                         outline: Outline, bible: Bible) -> CrossCheckReport:
    user = render(
        _TEMPLATE,
        premise_json=json.dumps(premise.model_dump(), ensure_ascii=False),
        outline_json=json.dumps(outline.model_dump(), ensure_ascii=False),
        bible_json=json.dumps(bible.model_dump(), ensure_ascii=False))
    return await call_json(client, user, CrossCheckReport, db_path,
                           project_id, "crosscheck")
