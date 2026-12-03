"""Test đợt v0.2.4 — 5 mục theo review của Claude trên tag v0.2.3.

Chạy offline với client giả / httpx MockTransport (không gọi API thật).
Mỗi mục có test tái hiện trước (FAIL khi chưa sửa, PASS sau khi sửa).
Chạy:
    python tests/test_v024.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TMPDIR = tempfile.mkdtemp()
os.environ["ISTORY_SETTINGS_FILE"] = os.path.join(TMPDIR, "settings.json")
os.environ["ISTORY_DB_PATH"] = os.path.join(TMPDIR, "truyen.db")

from app import config, db  # noqa: E402

FAKE_PREMISE = {
    "logline": "Gà trống Gô bị cáo bắt đi lúc nửa đêm.",
    "chu_de": "Tình bạn và lòng dũng cảm",
    "giong_van": "hài hước, ấm áp",
    "ngoi_ke": "ngôi thứ ba",
    "tom_tat": "Gô kiêu ngạo, Vàng lười biếng. Cáo bắt Gô đi.",
}
FAKE_SUMMARY = {
    "chuong": 1,
    "tom_tat": "Gô gáy đánh thức cả làng, cãi nhau với Vàng.",
    "su_kien_chinh": ["Gô gáy lúc rạng sáng"],
    "trang_thai_nhan_vat": [{"ten": "Gô", "trang_thai": "Đang giận Vàng"}],
    "tinh_tiet": [
        {"noi_dung": "Bóng cáo lướt qua hàng rào", "trang_thai": "da_gieo"}],
}


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'OK' if cond else 'FAIL'}] {name} {detail}")
    assert cond, f"{name} {detail}"


def test_item1_retry_after_cap() -> None:
    """Mục 1: chặn trên Retry-After 60 giây — server đòi chờ lâu hơn
    thì báo lỗi "hết lượt" ngay, thay vì chờ hàng giờ."""
    from app.llm.base import ApiError, retry_delay  # noqa: E402

    check("Retry-After 30s vẫn được chờ đúng 30s",
          retry_delay(429, 0, 30.0) == 30.0)
    check("Retry-After đúng 60s vẫn được chờ (chặn trên 60s)",
          retry_delay(429, 0, 60.0) == 60.0)
    for value, label in ((61.0, "61s"), (86400.0, "86400s")):
        try:
            retry_delay(429, 0, value)
            check(f"Retry-After {label} vượt chặn trên thì báo lỗi ngay",
                  False, f"(trả về thay vì raise)")
        except ApiError as exc:
            check(f"Retry-After {label} vượt chặn trên thì báo lỗi ngay",
                  exc.status == 429 and "Hết lượt" in exc.message
                  and "thử lại sau" in exc.message,
                  f"({exc.message})")
    check("Retry-After 86400s báo chờ 24 giờ (không phải 86400 giây)",
          _message_for(86400.0) == "Hết lượt gọi API, thử lại sau 24 giờ.")
    check("429 không có Retry-After thì chờ 5s rồi 10s như cũ",
          retry_delay(429, 0) == 5 and retry_delay(429, 1) == 10)


def _message_for(retry_after: float) -> str:
    """Lấy đúng thông báo lỗi mà retry_delay raise (để test chuỗi)."""
    from app.llm.base import ApiError, retry_delay  # noqa: E402
    try:
        retry_delay(429, 0, retry_after)
    except ApiError as exc:
        return exc.message
    return ""


async def test_item1_with_retry_no_wait_on_huge_retry_after() -> None:
    """Mục 1: with_retry gặp 429 kèm Retry-After 86400 thì báo lỗi
    ngay, không chờ giây nào, không thử lại lần nào."""
    from app.llm import base as base_mod  # noqa: E402
    from app.llm.base import ApiError  # noqa: E402

    real_sleep = asyncio.sleep
    recorded: list[float] = []

    async def fake_sleep(delay: float) -> None:
        recorded.append(delay)

    calls = {"n": 0}

    async def flaky():
        calls["n"] += 1
        raise ApiError(429, "rate limit", retry_after=86400.0)

    base_mod.asyncio.sleep = fake_sleep  # type: ignore[method-assign]
    try:
        try:
            await base_mod.with_retry(flaky)
            check("with_retry gặp Retry-After 86400 thì báo lỗi ngay",
                  False, "(không raise)")
        except ApiError as exc:
            check("with_retry gặp Retry-After 86400 thì báo lỗi ngay",
                  "Hết lượt" in exc.message
                  and "thử lại sau 24 giờ" in exc.message,
                  f"({exc.message})")
    finally:
        base_mod.asyncio.sleep = real_sleep  # type: ignore[method-assign]
    check("with_retry không chờ giây nào khi Retry-After vượt chặn trên",
          recorded == [], f"({recorded})")
    check("with_retry không thử lại khi Retry-After vượt chặn trên",
          calls["n"] == 1, f"({calls['n']} lần)")


async def test_item1_stream_no_wait_on_huge_retry_after() -> None:
    """Mục 1: stream Gemini gặp 429 kèm Retry-After 86400 thì báo lỗi
    ngay, không thử lại — giao diện không đứng im hàng giờ khi viết
    chương."""
    import httpx  # noqa: E402
    from app.llm import base as base_mod  # noqa: E402
    from app.llm import gemini as gm_mod  # noqa: E402
    from app.llm.base import ApiError, make_client as real_make_client  # noqa: E402

    attempts = {"n": 0}

    def handler(req):
        attempts["n"] += 1
        return httpx.Response(429, headers={"Retry-After": "86400"},
                              content=b"rate limit")

    real_sleep = asyncio.sleep
    recorded: list[float] = []

    async def fake_sleep(delay: float) -> None:
        recorded.append(delay)

    gm_mod.make_client = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(handler))
    base_mod.asyncio.sleep = fake_sleep  # type: ignore[method-assign]
    try:
        gm_mod._LAST_CALL = 0.0
        client = gm_mod.GeminiClient("key-gia", "fake-model", min_interval=0)
        try:
            [e async for e in client.generate_stream("sys", "user")]
            check("stream 429 kèm Retry-After 86400 thì báo lỗi ngay",
                  False, "(không raise)")
        except ApiError as exc:
            check("stream 429 kèm Retry-After 86400 thì báo lỗi ngay",
                  "Hết lượt" in exc.message
                  and "thử lại sau 24 giờ" in exc.message,
                  f"({exc.message})")
        check("stream không gọi lại API khi Retry-After vượt chặn trên",
              attempts["n"] == 1, f"({attempts['n']} lần)")
        check("stream không chờ giây nào khi Retry-After vượt chặn trên",
              recorded == [], f"({recorded})")
    finally:
        gm_mod.make_client = real_make_client
        base_mod.asyncio.sleep = real_sleep  # type: ignore[method-assign]
        gm_mod._LAST_CALL = 0.0


def test_item2_deepseek_max_tokens() -> None:
    """Mục 2: DeepSeek mặc định 32768, kẹp tối đa 384000 (tài liệu
    chính thức của DeepSeek: max_tokens từ 1 đến 384K). Gemini giữ
    nguyên mặc định 32768, tối đa 65536."""
    keys = ["ISTORY_DEEPSEEK_MAX_TOKENS", "TRUYEN_DEEPSEEK_MAX_TOKENS",
            "ISTORY_GEMINI_MAX_OUTPUT_TOKENS"]
    saved = {k: os.environ.get(k) for k in keys}
    try:
        for k in keys:
            os.environ.pop(k, None)
        check("mặc định DeepSeek max_tokens là 32768",
              config.max_output_tokens("deepseek") == 32768)
        os.environ["ISTORY_DEEPSEEK_MAX_TOKENS"] = "999999"
        check("DeepSeek kẹp về tối đa 384000",
              config.max_output_tokens("deepseek") == 384000)
        os.environ["ISTORY_DEEPSEEK_MAX_TOKENS"] = "32000"
        check("ISTORY_DEEPSEEK_MAX_TOKENS=32000 được dùng (không còn 8192)",
              config.max_output_tokens("deepseek") == 32000)
        check("mặc định Gemini maxOutputTokens vẫn 32768",
              config.max_output_tokens("gemini") == 32768)
        os.environ["ISTORY_GEMINI_MAX_OUTPUT_TOKENS"] = "999999"
        check("Gemini vẫn kẹp về tối đa 65536",
              config.max_output_tokens("gemini") == 65536)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_item2_env_example() -> None:
    """Mục 2: .env.example ghi đúng mặc định và tối đa mới của DeepSeek."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, ".env.example"),
              encoding="utf-8") as f:
        text = f.read()
    check(".env.example ghi DeepSeek mặc định 32768",
          "ISTORY_DEEPSEEK_MAX_TOKENS=32768" in text)
    check(".env.example ghi DeepSeek tối đa 384000",
          "384000" in text, f"({text!r})")
    check(".env.example không còn ghi DeepSeek tối đa 8192",
          "DeepSeek 8192" not in text)


def test_item2_factory_default() -> None:
    """Mục 2: factory truyền mặc định DeepSeek 32768 vào client."""
    from app.llm import factory as factory_mod  # noqa: E402
    keys = ["ISTORY_DEEPSEEK_API_KEY", "ISTORY_DEEPSEEK_MAX_TOKENS",
            "TRUYEN_DEEPSEEK_MAX_TOKENS"]
    saved = {k: os.environ.get(k) for k in keys}
    try:
        os.environ.pop("ISTORY_DEEPSEEK_MAX_TOKENS", None)
        os.environ.pop("TRUYEN_DEEPSEEK_MAX_TOKENS", None)
        os.environ["ISTORY_DEEPSEEK_API_KEY"] = "key-gia"
        client = factory_mod.get_client("deepseek")
        check("factory truyền mặc định DeepSeek 32768 vào client",
              getattr(client, "max_tokens", None) == 32768,
              f"({getattr(client, 'max_tokens', None)})")
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


async def main() -> None:
    test_item1_retry_after_cap()
    await test_item1_with_retry_no_wait_on_huge_retry_after()
    await test_item1_stream_no_wait_on_huge_retry_after()
    test_item2_deepseek_max_tokens()
    test_item2_env_example()
    test_item2_factory_default()
    print("\nTất cả test v0.2.4 đều đạt.")


if __name__ == "__main__":
    asyncio.run(main())
