"""Client Gemini — mẫu gọi API theo TMP Studio (đã chạy thật).

POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent
Header x-goog-api-key. JSON mode qua generationConfig.responseMimeType.
Streaming qua :streamGenerateContent?alt=sse.

Giãn cách: key miễn phí giới hạn lượt/phút theo model (Flash-Lite 15,
Flash thường 5 — đọc ở AI Studio 9–11/2026). Mặc định chờ tối thiểu 5
giây giữa các lần gọi để khỏi tự bắn 429.
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator

import httpx

from .base import (ApiError, LLMClient, LLMResult, RETRIABLE, make_client,
                   parse_retry_after, retry_delay, with_retry)

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

# Giãn cách dùng CHUNG cho mọi client Gemini (mức module): factory tạo
# client mới cho mỗi lần gọi nên lưu theo từng client thì khoảng chờ
# giữa lúc viết chương và lúc tóm tắt không có tác dụng.
_LAST_CALL = 0.0
_PACE_LOCK = asyncio.Lock()


class GeminiClient(LLMClient):
    provider = "gemini"

    def __init__(self, api_key: str, model: str,
                 min_interval: float = 5.0,
                 max_output_tokens: int | None = None):
        super().__init__(api_key, model)
        self.min_interval = min_interval
        # Không truyền thì giữ 8192 như trước; factory luôn truyền giá
        # trị từ config (mặc định 32768).
        self.max_output_tokens = max_output_tokens or 8192

    async def _pace(self) -> None:
        """Chờ đủ lâu từ lần gọi Gemini gần nhất (chung mọi client)."""
        global _LAST_CALL
        async with _PACE_LOCK:
            wait = self.min_interval - (time.time() - _LAST_CALL)
            if wait > 0:
                await asyncio.sleep(wait)
            _LAST_CALL = time.time()

    def _headers(self) -> dict:
        return {"x-goog-api-key": self.api_key,
                "Content-Type": "application/json"}

    @staticmethod
    def _extract_text(payload: dict) -> str:
        try:
            return payload["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ApiError(0, f"Gemini trả về khác thường: {payload}") from exc

    @staticmethod
    def _finish_reason(payload: dict) -> str:
        """Lý do dừng của chunk (STOP bình thường, MAX_TOKENS là bị cắt)."""
        try:
            return payload["candidates"][0].get("finishReason") or ""
        except (KeyError, IndexError, TypeError):
            return ""

    @staticmethod
    def _extract_usage(payload: dict) -> tuple[int, int]:
        usage = payload.get("usageMetadata") or {}
        return (int(usage.get("promptTokenCount") or 0),
                int(usage.get("candidatesTokenCount") or 0))

    async def generate(self, system: str, user: str,
                       expect_json: bool = False,
                       temperature: float = 0.7) -> LLMResult:
        await self._pace()
        url = f"{BASE_URL}/{self.model}:generateContent"
        body: dict = {
            "contents": [{"parts": [{"text": user}]}],
            "systemInstruction": {"parts": [{"text": system}]},
            "generationConfig": {"temperature": temperature,
                                 "maxOutputTokens": self.max_output_tokens},
        }
        if expect_json:
            body["generationConfig"]["responseMimeType"] = "application/json"

        async def call() -> LLMResult:
            async with make_client(180) as client:
                resp = await client.post(url, headers=self._headers(),
                                         json=body)
            if resp.status_code != 200:
                raise ApiError(resp.status_code,
                               resp.text[:500],
                               parse_retry_after(resp.headers))
            payload = resp.json()
            prompt_tokens, completion_tokens = self._extract_usage(payload)
            return LLMResult(
                text=self._extract_text(payload),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                model=self.model,
                truncated=self._finish_reason(payload) == "MAX_TOKENS")

        return await with_retry(call)

    async def generate_stream(
            self, system: str, user: str,
            temperature: float = 0.7) -> AsyncIterator[dict]:
        """Stream có thử lại khi lỗi tạm thời (429, 5xx, lỗi mạng) xảy
        ra trước khi có chữ nào. Đã có chữ rồi mới lỗi thì báo lỗi luôn
        chứ không thử lại (thử lại sẽ đẩy trùng chữ về UI)."""
        await self._pace()
        for attempt in range(3):
            yielded_any = False
            try:
                async for event in self._stream_inner(system, user,
                                                      temperature):
                    yielded_any = True
                    yield event
                return
            except ApiError as exc:
                if (exc.status not in RETRIABLE or yielded_any
                        or attempt == 2):
                    raise
                await asyncio.sleep(
                    retry_delay(exc.status, attempt, exc.retry_after))
            except (httpx.TransportError, httpx.TimeoutException) as exc:
                if yielded_any or attempt == 2:
                    raise ApiError(0, f"Lỗi mạng: {exc}") from exc
                await asyncio.sleep(retry_delay(0, attempt))

    async def _stream_inner(
            self, system: str, user: str,
            temperature: float = 0.7) -> AsyncIterator[dict]:
        url = (f"{BASE_URL}/{self.model}:streamGenerateContent?alt=sse")
        body: dict = {
            "contents": [{"parts": [{"text": user}]}],
            "systemInstruction": {"parts": [{"text": system}]},
            "generationConfig": {"temperature": temperature,
                                 "maxOutputTokens": self.max_output_tokens},
        }
        prompt_tokens = completion_tokens = 0
        finish_reason = ""
        async with make_client(300) as client:
            async with client.stream("POST", url, headers=self._headers(),
                                     json=body) as resp:
                if resp.status_code != 200:
                    detail = await resp.aread()
                    raise ApiError(resp.status_code,
                                   detail[:500].decode("utf-8", "replace"),
                                   parse_retry_after(resp.headers))
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    try:
                        payload = json.loads(line[5:].strip())
                    except ValueError:
                        continue
                    prompt_tokens, completion_tokens = self._extract_usage(
                        payload)
                    reason = self._finish_reason(payload)
                    if reason:
                        finish_reason = reason
                    try:
                        text = self._extract_text(payload)
                    except ApiError:
                        continue
                    if text:
                        yield {"delta": text}
        if finish_reason == "MAX_TOKENS":
            yield {"truncated": True, "finish_reason": finish_reason}
        yield {"usage": {"prompt_tokens": prompt_tokens,
                         "completion_tokens": completion_tokens}}
