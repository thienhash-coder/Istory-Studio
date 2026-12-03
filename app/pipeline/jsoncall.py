"""Gọi LLM để lấy JSON có cấu trúc, validate bằng Pydantic.

AI thỉnh thoảng trả JSON thừa dấu phẩy, thiếu ngoặc, hoặc kèm lời giải
thích ngoài JSON. Hàm này: cắt bỏ phần ngoài JSON, validate, sai thì gửi
lại lỗi cho AI tự sửa, tối đa 3 lần. Vẫn sai thì raise lỗi rõ ràng.
"""
from __future__ import annotations

import json
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .. import db as dbmod
from ..llm.base import LLMClient
from ..tokenlog import log_usage

T = TypeVar("T", bound=BaseModel)

SYSTEM_JSON = (
    "Bạn là biên kịch truyện tiếng Việt. Chỉ trả về JSON thuần, đúng định "
    "dạng đã yêu cầu, không thêm lời giải thích, không bọc trong "
    "markdown code fence."
)


def _extract_json(text: str) -> str:
    """Cắt lấy phần JSON trong câu trả lời (bỏ lời dẫn, bỏ ```json)."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        lines = [ln for ln in lines
                 if not ln.strip().startswith("```")]
        text = "\n".join(lines).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError(f"Không tìm thấy JSON trong trả lời: {text[:300]}")
    return text[start:end + 1]


async def call_json(client: LLMClient, user_prompt: str, model_cls: type[T],
                    db_path: str | None, project_id: int, step: str,
                    attempts: int = 3) -> T:
    """Gọi LLM lấy JSON, validate bằng model_cls. Trả về object đã
    validate. Ghi log token cho cả lần gọi chính lẫn lần sửa (nếu có)."""
    last_error: Exception | None = None
    prompt = user_prompt
    for attempt in range(attempts):
        result = await client.generate(SYSTEM_JSON, prompt,
                                       expect_json=True)
        log_usage(db_path, project_id, step, client.provider,
                  client.model, result.prompt_tokens,
                  result.completion_tokens)
        if result.truncated:
            # Phản hồi bị cắt cụt do vượt giới hạn token: JSON dở dang,
            # gửi lại cho AI tự sửa cũng sẽ cắt nữa nên báo rõ ngay.
            raise ValueError(
                "Phản hồi bị cắt cụt do vượt giới hạn token của model. "
                "Hãy thử lại, hoặc giảm độ dài yêu cầu rồi gọi lại.")
        try:
            data = json.loads(_extract_json(result.text))
            return model_cls.model_validate(data)
        except (ValueError, ValidationError) as exc:
            last_error = exc
            # Gửi lại lỗi cụ thể để AI tự sửa, kèm kết quả sai lần trước.
            prompt = (
                f"{user_prompt}\n\n"
                f"Kết quả trước của bạn SAI định dạng, lỗi: {exc}.\n"
                f"Kết quả sai đó:\n{result.text[:2000]}\n\n"
                f"Hãy trả lại đúng JSON theo yêu cầu, chỉ JSON thuần.")
    raise RuntimeError(
        f"AI trả JSON sai định dạng {attempts} lần ở bước {step}: "
        f"{last_error}")
