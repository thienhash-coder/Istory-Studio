"""Bước 6 — Bộ nhớ sau mỗi chương: tóm tắt, sự kiện, trạng thái nhân
vật, tình tiết đã gieo/chưa giải quyết (JSON).

Tóm tắt được lưu vào chapters.summary_json. Khi viết chương sau, các
tóm tắt này được gộp lại thành "tom_tat_truoc" đưa vào prompt viết.
"""
from __future__ import annotations

import json

from ..llm.base import LLMClient
from ..models import ChapterSummary, TinhTiet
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
    summary = await call_json(client, user, ChapterSummary, db_path,
                              project_id, f"memory_chuong_{chapter_number}")
    # Nếu AI trả tinh_tiet rỗng thì mọi tình tiết chưa giải quyết biến
    # mất vĩnh viễn (việc gộp phụ thuộc hoàn toàn vào AI). Giữ lại các
    # tình tiết da_gieo của bản tóm tắt mới nhất trước đó.
    if not summary.tinh_tiet and previous_summaries:
        latest = previous_summaries[-1]
        kept = [TinhTiet(**t) for t in (latest.get("tinh_tiet") or [])
                if isinstance(t, dict)
                and t.get("trang_thai") == "da_gieo"
                and t.get("noi_dung")]
        if kept:
            summary.tinh_tiet = kept
    return summary


def build_previous_context(summaries: list[dict]) -> str:
    """Gộp tóm tắt các chương trước thành một đoạn văn cho prompt viết.

    Tình tiết chưa giải quyết chỉ lấy từ tóm tắt MỚI NHẤT: prompt bộ nhớ
    đã bắt AI gộp sẵn các tình tiết từ các chương trước vào tóm tắt mới,
    nên khớp theo chữ giữa các chương sẽ báo sai — tình tiết đã giải
    quyết nhưng diễn đạt khác chữ vẫn bị báo là chưa giải quyết.
    """
    if not summaries:
        return ""
    latest = summaries[-1]
    open_threads: list[str] = []
    seen_open: set[str] = set()
    for thread in latest.get("tinh_tiet") or []:
        content = thread.get("noi_dung")
        if (thread.get("trang_thai") == "da_gieo"
                and content and content not in seen_open):
            seen_open.add(content)
            open_threads.append(content)
    parts = []
    for idx, summary in enumerate(summaries):
        lines = [f"Chương {summary.get('chuong')}: "
                 f"{summary.get('tom_tat', '')}"]
        events = summary.get("su_kien_chinh") or []
        if events:
            lines.append("Sự kiện chính: " + "; ".join(events))
        states = summary.get("trang_thai_nhan_vat") or []
        if states:
            lines.append("Nhân vật: " + "; ".join(
                f"{s.get('ten')} ({s.get('trang_thai')})" for s in states))
        # Chỉ in trạng thái cuối chương của chương GẦN NHẤT, nhãn
        # "TRẠNG THÁI HIỆN TẠI": in của mọi chương thì model dễ lẫn
        # trạng thái cũ và hiện tại (mục 3 đợt v0.3.1).
        if idx == len(summaries) - 1:
            end_state = summary.get("trang_thai_cuoi_chuong") or ""
            if end_state:
                lines.append(
                    f"TRẠNG THÁI HIỆN TẠI (cuối chương "
                    f"{summary.get('chuong')}): {end_state}")
        # Chỉ tóm tắt mới nhất mới có dòng tình tiết chưa giải quyết.
        if idx == len(summaries) - 1 and open_threads:
            lines.append("Tình tiết chưa giải quyết: "
                         + "; ".join(open_threads))
        parts.append("\n".join(lines))
    return "\n\n".join(parts)
