"""Interface chung cho mọi nhà cung cấp AI.

Đổi provider chỉ cần thêm một class con mới, không sửa pipeline. Mỗi lần
gọi trả về LLMResult kèm số token thật do API báo (dùng để ghi log chi phí).
"""
from __future__ import annotations

import asyncio
import math
import os
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx


class ApiError(Exception):
    """Lỗi HTTP từ nhà cung cấp. status 0 = lỗi mạng/timeout.
    retry_after (giây) lấy từ header Retry-After của server khi có."""

    def __init__(self, status: int, message: str,
                 retry_after: float | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.retry_after = retry_after


@dataclass
class LLMResult:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""
    # True khi phản hồi bị cắt cụt do vượt giới hạn token của model
    # (Gemini finishReason=MAX_TOKENS, DeepSeek finish_reason="length").
    truncated: bool = False


# Chỉ lỗi tạm thời mới thử lại (mẫu theo TMP Studio): mạng/timeout, 429,
# 500/502/503/504. Lỗi key sai (401), model không tồn tại (404), hết tiền
# (402) thì báo ngay, thử lại cũng vô ích.
RETRIABLE = {0, 429, 500, 502, 503, 504}

# Chặn trên cho Retry-After: server đòi chờ lâu hơn thì không chờ mà báo
# lỗi ngay — với key miễn phí hết quota ngày, Retry-After có thể là
# 86400 giây (cả ngày); chờ đủ thì giao diện đứng im hàng giờ.
MAX_RETRY_AFTER = 60.0


def _format_wait(seconds: float) -> str:
    """86400 giây -> "24 giờ", 61 giây -> "2 phút" (làm tròn lên)."""
    if seconds >= 3600:
        return f"{math.ceil(seconds / 3600)} giờ"
    return f"{math.ceil(seconds / 60)} phút"


def parse_retry_after(headers) -> float | None:
    """Đọc header Retry-After -> số giây nên chờ. Hỗ trợ dạng số giây
    ("120") và dạng ngày HTTP. Trả None nếu không có hoặc đọc không được."""
    try:
        raw = headers.get("retry-after")
    except Exception:  # noqa: BLE001 - headers lạ thì coi như không có
        return None
    if raw is None:
        return None
    raw = str(raw).strip()
    try:
        value = float(raw)
        return value if value >= 0 else None
    except ValueError:
        pass
    try:
        from datetime import datetime, timezone
        from email.utils import parsedate_to_datetime
        moment = parsedate_to_datetime(raw)
        if moment is None:
            return None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return max(0.0,
                   (moment - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return None


def retry_delay(status: int, attempt: int,
                retry_after: float | None = None) -> float:
    """Thời gian chờ trước lần thử lại thứ attempt (0, 1, ...).

    Lỗi 429 mà server gửi Retry-After thì chờ đúng số giây đó (thay vì
    tổng cố định). Không có Retry-After: 429 chờ 5s, 10s, 20s — chờ
    1-2s rồi gọi lại thì gần như chắc chắn lại dính 429. Lỗi khác:
    1s, 2s, 4s như trước. Retry-After vượt chặn trên 60 giây thì raise
    ApiError "hết lượt" ngay, không chờ — cả with_retry lẫn vòng lặp
    thử lại của stream đều gọi hàm này nên đều được chặn.
    """
    if status == 429 and retry_after is not None:
        if retry_after > MAX_RETRY_AFTER:
            raise ApiError(
                429,
                "Hết lượt gọi API, thử lại sau "
                f"{_format_wait(retry_after)}.",
                retry_after=retry_after)
        return retry_after
    if status == 429:
        return 5 * (2 ** attempt)
    return 2 ** attempt


def make_client(timeout: float) -> httpx.AsyncClient:
    """Tạo HTTP client.

    trust_env=False: httpx đọc NO_PROXY từ môi trường và crash ngay khi
    khởi tạo nếu NO_PROXY chứa địa chỉ IPv6 dạng [fd8b:...::1] (gặp trên
    máy ảo dùng chung — lỗi "Invalid port: ':1]'"). Nên tự đọc proxy từ
    biến môi trường (nếu có) và truyền thẳng vào, thay vì để httpx tự
    đọc môi trường. Máy Windows nhà thường không đặt proxy nên sẽ nối
    thẳng tới API.
    """
    proxy = (os.environ.get("HTTPS_PROXY")
             or os.environ.get("https_proxy")
             or os.environ.get("HTTP_PROXY")
             or os.environ.get("http_proxy") or None)
    return httpx.AsyncClient(timeout=timeout, trust_env=False,
                             proxy=proxy)


async def with_retry(func, attempts: int = 3):
    """Chạy func() tối đa attempts lần, chỉ thử lại lỗi tạm thời.
    func phải raise ApiError khi lỗi HTTP."""
    last_exc: Exception | None = None
    for attempt in range(attempts):
        try:
            return await func()
        except ApiError as exc:
            last_exc = exc
            if exc.status not in RETRIABLE or attempt == attempts - 1:
                raise
            await asyncio.sleep(
                retry_delay(exc.status, attempt, exc.retry_after))
        except (httpx.TransportError, httpx.TimeoutException) as exc:
            last_exc = ApiError(0, f"Lỗi mạng: {exc}")
            if attempt == attempts - 1:
                raise last_exc
            await asyncio.sleep(retry_delay(0, attempt))
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("Lỗi LLM không rõ nguyên nhân.")


class LLMClient(ABC):
    """Một nhà cung cấp AI. generate() cho bước JSON, generate_stream()
    cho bước viết chương (đẩy từng đoạn chữ về UI ngay khi có)."""

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model

    @property
    @abstractmethod
    def provider(self) -> str:
        ...

    @abstractmethod
    async def generate(self, system: str, user: str,
                       expect_json: bool = False,
                       temperature: float = 0.7) -> LLMResult:
        ...

    @abstractmethod
    async def generate_stream(
            self, system: str, user: str,
            temperature: float = 0.7) -> AsyncIterator[dict]:
        """Yield từng dict {"delta": "..."} khi có chữ mới, cuối cùng
        yield {"usage": {"prompt_tokens": n, "completion_tokens": n}}."""
        ...
