"""Bước 6 — Bộ nhớ sau mỗi chương: tóm tắt, sự kiện, trạng thái nhân
vật, tình tiết đã gieo/chưa giải quyết (JSON).

Tóm tắt được lưu vào chapters.summary_json. Khi viết chương sau, các
tóm tắt này được gộp lại thành "tom_tat_truoc" đưa vào prompt viết.
"""
from __future__ import annotations

import json

from ..llm.base import LLMClient
from ..models import ChapterSummary
from .jsoncall import call_json
from .prompts import load_prompt, render

_TEMPLATE = load_prompt("memory")


async def run_summary(client: LLMClient, db_path: str | None,
                      project_id: int, chapter_number: int,
                      chapter_content: str,
                      previous_summaries: list[dict]) -> ChapterSummary:
    """Tóm tắt chương vừa viết, gộp tình tiết với các chương trước."""
    user = render(
        _TEMPLATE,
        tom_tat_truoc_json=json.dumps(previous_summaries,
                                      ensure_ascii=False),
        so_chuong=str(chapter_number),
        noi_dung_chuong=chapter_content)
    return await call_json(client, user, ChapterSummary, db_path,
                           project_id, f"memory_chuong_{chapter_number}")


def build_previous_context(summaries: list[dict]) -> str:
    """Gộp tóm tắt các chương trước thành một đoạn văn cho prompt viết."""
    if not summaries:
        return ""
    parts = []
    for summary in summaries:
        lines = [f"Chương {summary.get('chuong')}: "
                 f"{summary.get('tom_tat', '')}"]
        events = summary.get("su_kien_chinh") or []
        if events:
            lines.append("Sự kiện chính: " + "; ".join(events))
        states = summary.get("trang_thai_nhan_vat") or []
        if states:
            lines.append("Nhân vật: " + "; ".join(
                f"{s.get('ten')} ({s.get('trang_thai')})" for s in states))
        open_threads = [t.get("noi_dung") for t in
                        (summary.get("tinh_tiet") or [])
                        if t.get("trang_thai") == "da_gieo"]
        if open_threads:
            lines.append("Tình tiết chưa giải quyết: "
                         + "; ".join(open_threads))
        parts.append("\n".join(lines))
    return "\n\n".join(parts)
