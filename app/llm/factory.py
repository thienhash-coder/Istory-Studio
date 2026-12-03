"""Chọn client theo provider. Thêm provider mới chỉ cần thêm một nhánh
ở đây (và một file client mới), pipeline không phải sửa gì."""
from __future__ import annotations

from .. import config
from .base import LLMClient
from .deepseek import DeepSeekClient
from .gemini import GeminiClient


def get_client(provider: str) -> LLMClient:
    """Trả về client cho provider. Raise RuntimeError rõ ràng khi chưa
    có key — UI bắt lỗi này và nhắc nhập key trong mục Cài đặt."""
    provider = (provider or "").lower()
    if provider not in config.PROVIDERS:
        raise RuntimeError(f"Không có provider: {provider!r}.")
    api_key = config.get_key(provider)
    if not api_key:
        label = config.PROVIDERS[provider]["label"]
        raise RuntimeError(
            f"Chưa nhập API key cho {label}. Nhập key trong mục Cài đặt"
            f" của tool (key chỉ lưu trên máy của bạn).")
    model = config.model_for(provider)
    max_tokens = config.max_output_tokens(provider)
    if provider == "gemini":
        return GeminiClient(api_key, model,
                            max_output_tokens=max_tokens)
    return DeepSeekClient(api_key, model, max_tokens=max_tokens)
