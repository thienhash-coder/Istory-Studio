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


class EmptyThreadsSummaryClient:
    """Client giả: tóm tắt mới trả tinh_tiet rỗng (AI quên gộp)."""

    provider = "fake"
    model = "fake-model"

    def __init__(self, summary: dict):
        self.summary = summary

    async def generate(self, system, user, expect_json=False,
                       temperature=0.7):
        from app.llm.base import LLMResult  # noqa: E402
        return LLMResult(
            text=json.dumps(self.summary, ensure_ascii=False),
            prompt_tokens=5, completion_tokens=5, model=self.model)

    async def generate_stream(self, system, user, temperature=0.7):
        yield {"usage": {"prompt_tokens": 5, "completion_tokens": 5}}


async def test_item4_keep_open_threads_when_new_summary_empty() -> None:
    """Mục 4: tóm tắt mới trả tinh_tiet rỗng thì giữ lại tình tiết
    da_gieo của bản tóm tắt trước — không để tình tiết chưa giải quyết
    biến mất vĩnh viễn chỉ vì một lần AI quên gộp."""
    from app.pipeline import memory as memory_mod  # noqa: E402
    db.init_db(config.DB_PATH)
    project_id = db.create_project(
        config.DB_PATH, "Gô và Vàng", "Gà trống bị cáo bắt",
        "thiếu nhi", "hài hước", "ngan", 200, 3, "fake")
    previous = [dict(FAKE_SUMMARY)]
    empty_summary = {
        "chuong": 2, "tom_tat": "Vàng đi tìm cáo.",
        "su_kien_chinh": [], "trang_thai_nhan_vat": [], "tinh_tiet": []}
    result = await memory_mod.run_summary(
        EmptyThreadsSummaryClient(empty_summary), config.DB_PATH,
        project_id, 2, "nội dung chương 2", previous)
    kept = [t.noi_dung for t in result.tinh_tiet]
    check("tóm tắt mới rỗng thì giữ lại tình tiết da_gieo của bản trước",
          kept == ["Bóng cáo lướt qua hàng rào"], f"({kept})")
    check("tình tiết giữ lại vẫn mang trạng thái da_gieo",
          all(t.trang_thai == "da_gieo" for t in result.tinh_tiet))

    # Đối chứng: tóm tắt mới có tình tiết thì giữ nguyên của nó.
    new_summary = {
        "chuong": 2, "tom_tat": "Vàng mất dấu cáo.",
        "su_kien_chinh": [], "trang_thai_nhan_vat": [],
        "tinh_tiet": [{"noi_dung": "Vàng mất dấu cáo ở bờ sông",
                       "trang_thai": "da_gieo"}]}
    result2 = await memory_mod.run_summary(
        EmptyThreadsSummaryClient(new_summary), config.DB_PATH,
        project_id, 2, "nội dung chương 2", previous)
    check("tóm tắt mới có tình tiết thì giữ nguyên của nó",
          [t.noi_dung for t in result2.tinh_tiet]
          == ["Vàng mất dấu cáo ở bờ sông"],
          f"({[t.noi_dung for t in result2.tinh_tiet]})")

    # Đối chứng: bản trước không có tóm tắt nào thì kết quả vẫn rỗng.
    result3 = await memory_mod.run_summary(
        EmptyThreadsSummaryClient(empty_summary), config.DB_PATH,
        project_id, 2, "nội dung chương 2", [])
    check("bản trước không có tóm tắt nào thì kết quả vẫn rỗng",
          result3.tinh_tiet == [])

    # Đối chứng: bản trước chỉ có tình tiết đã giải quyết thì không
    # giữ lại (chỉ giữ da_gieo).
    prev_resolved = [dict(FAKE_SUMMARY, tinh_tiet=[
        {"noi_dung": "Bí mật trong lá thư đã được tiết lộ",
         "trang_thai": "da_giai_quyet"}])]
    result4 = await memory_mod.run_summary(
        EmptyThreadsSummaryClient(empty_summary), config.DB_PATH,
        project_id, 2, "nội dung chương 2", prev_resolved)
    check("tình tiết đã giải quyết ở bản trước không được giữ lại",
          result4.tinh_tiet == [],
          f"({[t.noi_dung for t in result4.tinh_tiet]})")


def test_item5_readme_fixed_address() -> None:
    """Mục 5 (hướng a): README không còn nói đổi được cổng — địa chỉ
    chạy cố định 127.0.0.1:8000; .env.example không còn liệt kê
    ISTORY_HOST/ISTORY_PORT như cài đặt có tác dụng."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "README.md"), encoding="utf-8") as f:
        readme = f.read()
    check("README không còn nói đổi được cổng chạy",
          "cổng chạy" not in readme)
    check("README ghi rõ địa chỉ chạy cố định 127.0.0.1:8000",
          "cố định" in readme and "127.0.0.1:8000" in readme,
          f"({readme[readme.find('Cấu hình nâng cao'):][:300]!r})")
    with open(os.path.join(root, ".env.example"),
              encoding="utf-8") as f:
        env_example = f.read()
    check(".env.example không còn ISTORY_HOST/ISTORY_PORT",
          "ISTORY_HOST=" not in env_example
          and "ISTORY_PORT=" not in env_example)


async def main() -> None:
    test_item1_retry_after_cap()
    await test_item1_with_retry_no_wait_on_huge_retry_after()
    await test_item1_stream_no_wait_on_huge_retry_after()
    test_item2_deepseek_max_tokens()
    test_item2_env_example()
    test_item2_factory_default()
    await test_item4_keep_open_threads_when_new_summary_empty()
    test_item5_readme_fixed_address()
    print("\nTất cả test v0.2.4 đều đạt.")


if __name__ == "__main__":
    asyncio.run(main())
