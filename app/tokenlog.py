"""Bảng giá ước tính (USD / 1 triệu token) và ghi log token.

Giá lấy theo bảng giá công bố của nhà cung cấp; giá có thể đổi theo thời
gian nên chi phí hiển thị trong tool luôn là ƯỚC TÍNH — kiểm tra bảng giá
chính thức nếu cần con số chính xác. Gemini Flash-Lite ở gói miễn phí
tính là 0. Model không có trong bảng thì cost_usd = None (ghi "chưa rõ").
"""
from __future__ import annotations

from . import db

# (giá input, giá output) USD / 1M token.
PRICE_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.0, 0.0),  # gói miễn phí
    "gemini-2.5-flash-lite": (0.0, 0.0),
    "deepseek-flash": (0.15, 0.60),
    "deepseek-chat": (0.27, 1.10),
}


def estimate_cost(model: str, prompt_tokens: int,
                  completion_tokens: int) -> float | None:
    price = PRICE_PER_1M.get(model)
    if price is None:
        return None
    return (prompt_tokens * price[0] + completion_tokens * price[1]) / 1_000_000


def log_usage(db_path: str | None, project_id: int, step: str,
              provider: str, model: str, prompt_tokens: int,
              completion_tokens: int) -> float | None:
    """Ghi một lần gọi LLM vào token_logs, trả về chi phí ước tính."""
    cost = estimate_cost(model, prompt_tokens, completion_tokens)
    db.log_token(db_path, project_id, step, provider, model,
                 prompt_tokens, completion_tokens, cost)
    return cost
