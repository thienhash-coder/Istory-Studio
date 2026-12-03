"""Bước 1 — Premise: từ ý tưởng tạo logline, chủ đề, giọng văn, ngôi kể."""
from __future__ import annotations

from ..llm.base import LLMClient
from ..models import Premise
from .jsoncall import call_json
from .prompts import load_prompt, render

_TEMPLATE = load_prompt("premise")


async def run_premise(client: LLMClient, db_path: str | None,
                      project_id: int, idea: str, genre: str, voice: str,
                      length_kind: str) -> Premise:
    user = render(_TEMPLATE, y_tuong=idea, the_loai=genre,
                  giong_van=voice or "tự chọn theo thể loại",
                  do_dai=("truyện ngắn" if length_kind == "ngan"
                          else "truyện dài"))
    return await call_json(client, user, Premise, db_path, project_id,
                           "premise")
