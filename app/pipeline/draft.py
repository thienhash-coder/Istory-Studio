"""Bước 5 — Viết bản nháp một chương (streaming).

Nhận vào: premise + outline chương đó + beat sheet của chương. Giai đoạn
2 sẽ truyền thêm bible và tóm tắt các chương trước qua hai tham số tùy
chọn bible_json / tom_tat_truoc (mặc định rỗng — chương 1 chưa có chương
trước nên không cần).

Sau khi viết xong, đếm số từ: nếu lệch mục tiêu quá ±10% thì tự viết lại
một lần (cũng streaming) với yêu cầu mở rộng/thu gọn về đúng khoảng từ,
giữ nguyên nội dung và giọng văn.
"""
from __future__ import annotations

import json
from collections.abc import AsyncIterator

from ..llm.base import LLMClient
from ..models import BeatSheet, ChapterOutlineItem, Premise
from ..tokenlog import log_usage
from .prompts import load_prompt, render

_TEMPLATE = load_prompt("draft_chapter")

SYSTEM_DRAFT = (
    "Bạn là nhà văn viết truyện tiếng Việt. Viết đúng yêu cầu trong "
    "prompt, chỉ trả về nội dung chương truyện, không thêm lời dẫn, "
    "không thêm tiêu đề ngoài tiêu đề chương đã cho."
)

_TRUNCATED_WARNING = (
    "Cảnh báo: chương bị cắt cụt do vượt giới hạn token của model "
    "(chưa viết hết). Hãy giảm số từ mục tiêu hoặc chia chương nhỏ "
    "hơn rồi bấm 'Viết chương này' lại.")


def count_words(text: str) -> int:
    """Đếm từ theo khoảng trắng (đủ dùng cho tiếng Việt)."""
    return len(text.split())


def _within_range(word_count: int, target: int) -> bool:
    return abs(word_count - target) <= target * 0.10


async def _stream_once(client: LLMClient, system: str, user: str,
                       temperature: float) -> AsyncIterator[dict]:
    """Stream một lần viết, yield các event {"delta": ...} và cuối cùng
    {"usage": {...}}. Trả về (full_text, prompt_tokens, completion_tokens,
    truncated) qua event {"done": {...}} cuối cùng."""
    full_text = ""
    prompt_tokens = completion_tokens = 0
    truncated = False
    finish_reason = ""
    async for event in client.generate_stream(system, user, temperature):
        if "delta" in event:
            full_text += event["delta"]
            yield {"delta": event["delta"]}
        elif "truncated" in event:
            truncated = True
            finish_reason = event.get("finish_reason", "")
        elif "usage" in event:
            prompt_tokens = event["usage"].get("prompt_tokens", 0)
            completion_tokens = event["usage"].get("completion_tokens", 0)
    yield {"done": {"text": full_text,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "truncated": truncated,
                    "finish_reason": finish_reason}}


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


async def draft_chapter_stream(
        client: LLMClient, db_path: str | None, project_id: int,
        premise: Premise, chapter: ChapterOutlineItem, beats: BeatSheet,
        target_words: int, temperature: float = 0.7,
        bible_json: str = "", tom_tat_truoc: str = "",
        outline_later: list | None = None,
) -> AsyncIterator[dict]:
    """Stream viết chương. Yield event {"delta"} khi có chữ, {"note"}
    khi chuyển sang lần sửa độ dài, {"done": {...}} cuối cùng với nội
    dung đầy đủ, số từ, và cờ đạt mục tiêu hay không."""
    user = render(
        _TEMPLATE,
        premise_json=json.dumps(premise.model_dump(), ensure_ascii=False),
        chuong_json=json.dumps(chapter.model_dump(), ensure_ascii=False),
        beats_json=json.dumps(beats.model_dump(), ensure_ascii=False),
        so_tu_muc_tieu=str(target_words),
        bible_json=bible_json or "(chưa có — sẽ thêm ở Giai đoạn 2)",
        tom_tat_truoc=tom_tat_truoc or "(chương đầu tiên, chưa có chương trước)",
        outline_cac_chuong_sau=_later_chapters_text(outline_later))

    text = ""
    truncated = False
    async for event in _stream_once(client, SYSTEM_DRAFT, user, temperature):
        if "delta" in event:
            yield event
        elif "done" in event:
            text = event["done"]["text"]
            truncated = event["done"].get("truncated", False)
            log_usage(db_path, project_id,
                      f"draft_chuong_{chapter.so_chuong}",
                      client.provider, client.model,
                      event["done"]["prompt_tokens"],
                      event["done"]["completion_tokens"])

    word_count = count_words(text)
    if truncated or _within_range(word_count, target_words):
        # Bị cắt cụt thì KHÔNG gọi lại bước sửa độ dài: bản cụt thường
        # lệch số từ nên viết lại "mở rộng thêm" chỉ tốn gấp đôi chi phí
        # mà vẫn bị cắt lại — chỉ cảnh báo để người dùng viết lại.
        yield {"done": {"text": text, "word_count": word_count,
                        "target_words": target_words,
                        "in_range": _within_range(word_count, target_words),
                        "repaired": False,
                        "truncated": truncated}}
        if truncated:
            yield {"warning": _TRUNCATED_WARNING}
        return

    # Lệch quá ±10%: viết lại một lần, yêu cầu đúng khoảng từ.
    huong = "mở rộng thêm" if word_count < target_words else "thu gọn lại"
    yield {"note": f"Bản nháp {word_count} từ, lệch mục tiêu "
                   f"{target_words} từ — đang {huong} về đúng khoảng."}
    user_sua = (
        f"{user}\n\nBẢN NHÁP VỪA VIẾT CÓ {word_count} TỪ, LỆCH MỤC TIÊU "
        f"{target_words} TỪ. Hãy viết lại toàn bộ chương, {huong} nội dung "
        f"để đạt {target_words} từ (±10%), giữ nguyên các cảnh, nhân vật, "
        f"giọng văn và kết chương trong outline. Chỉ trả về nội dung "
        f"chương.")
    text2 = ""
    async for event in _stream_once(client, SYSTEM_DRAFT, user_sua,
                                    temperature):
        if "delta" in event:
            yield event
        elif "done" in event:
            text2 = event["done"]["text"]
            truncated = event["done"].get("truncated", False)
            log_usage(db_path, project_id,
                      f"draft_chuong_{chapter.so_chuong}_sua_do_dai",
                      client.provider, client.model,
                      event["done"]["prompt_tokens"],
                      event["done"]["completion_tokens"])
    word_count2 = count_words(text2)
    yield {"done": {"text": text2, "word_count": word_count2,
                    "target_words": target_words,
                    "in_range": _within_range(word_count2, target_words),
                    "repaired": True, "truncated": truncated}}
    if truncated:
        yield {"warning": _TRUNCATED_WARNING}
