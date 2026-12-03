"""Client DeepSeek — API tương thích OpenAI chat completions.

POST https://api.deepseek.com/v1/chat/completions, Bearer key.
JSON mode qua response_format {"type": "json_object"}.
Streaming qua stream=true, đọc SSE từng dòng data:.
"""
from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx

from .base import ApiError, LLMClient, LLMResult, make_client, with_retry

BASE_URL = "https://api.deepseek.com/v1"


class DeepSeekClient(LLMClient):
    provider = "deepseek"

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"}

    async def generate(self, system: str, user: str,
                       expect_json: bool = False,
                       temperature: float = 0.7) -> LLMResult:
        url = f"{BASE_URL}/chat/completions"
        body: dict = {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "temperature": temperature,
            "max_tokens": 8000,
        }
        if expect_json:
            body["response_format"] = {"type": "json_object"}

        async def call() -> LLMResult:
            async with make_client(180) as client:
                resp = await client.post(url, headers=self._headers(),
                                         json=body)
            if resp.status_code != 200:
                raise ApiError(resp.status_code, resp.text[:500])
            payload = resp.json()
            try:
                text = payload["choices"][0]["message"]["content"]
                finish_reason = payload["choices"][0].get(
                    "finish_reason") or ""
            except (KeyError, IndexError, TypeError) as exc:
                raise ApiError(
                    0, f"DeepSeek trả về khác thường: {payload}") from exc
            usage = payload.get("usage") or {}
            return LLMResult(
                text=text or "",
                prompt_tokens=int(usage.get("prompt_tokens") or 0),
                completion_tokens=int(usage.get("completion_tokens") or 0),
                model=self.model,
                truncated=finish_reason == "length")

        return await with_retry(call)

    async def generate_stream(
            self, system: str, user: str,
            temperature: float = 0.7) -> AsyncIterator[dict]:
        url = f"{BASE_URL}/chat/completions"
        body: dict = {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "temperature": temperature,
            "max_tokens": 8000,
            "stream": True,
        }
        prompt_tokens = completion_tokens = 0
        finish_reason = ""
        async with make_client(300) as client:
            async with client.stream("POST", url, headers=self._headers(),
                                     json=body) as resp:
                if resp.status_code != 200:
                    detail = await resp.aread()
                    raise ApiError(resp.status_code,
                                   detail[:500].decode("utf-8", "replace"))
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        payload = json.loads(data)
                    except ValueError:
                        continue
                    usage = payload.get("usage") or {}
                    if usage:
                        prompt_tokens = int(usage.get("prompt_tokens") or 0)
                        completion_tokens = int(
                            usage.get("completion_tokens") or 0)
                    try:
                        choice = payload["choices"][0]
                    except (KeyError, IndexError, TypeError):
                        continue
                    reason = choice.get("finish_reason") or ""
                    if reason:
                        finish_reason = reason
                    try:
                        delta = (choice["delta"].get("content") or "")
                    except (KeyError, IndexError, TypeError):
                        continue
                    if delta:
                        yield {"delta": delta}
        if finish_reason == "length":
            yield {"truncated": True, "finish_reason": finish_reason}
        yield {"usage": {"prompt_tokens": prompt_tokens,
                         "completion_tokens": completion_tokens}}
