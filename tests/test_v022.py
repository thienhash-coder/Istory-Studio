"""Test đợt v0.2.2 — 8 lỗi theo review của Claude trên tag v0.2.1.

Chạy offline với client giả / httpx MockTransport (không gọi API thật).
Mỗi lỗi có một test tái hiện trước (FAIL khi chưa sửa, PASS sau khi sửa).
Chạy:
    python tests/test_v022.py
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
from app.main import ApplyEditRequest, apply_edit  # noqa: E402
from app.models import ChapterSummary  # noqa: E402

FAKE_PREMISE = {
    "logline": "Gà trống Gô bị cáo bắt đi lúc nửa đêm.",
    "chu_de": "Tình bạn và lòng dũng cảm",
    "giong_van": "hài hước, ấm áp",
    "ngoi_ke": "ngôi thứ ba",
    "tom_tat": "Gô kiêu ngạo, Vàng lười biếng. Cáo bắt Gô đi.",
}
FAKE_OUTLINE = {
    "tong_so_chuong": 1,
    "chapters": [
        {"so_chuong": 1, "tieu_de": "Tiếng gáy lúc rạng sáng",
         "muc_tieu": "Giới thiệu Gô và Vàng",
         "xung_dot": "Gô chê Vàng lười, Vàng giận",
         "dien_bien": ["Gô gáy đánh thức cả làng", "Vàng ngủ gật khi trực",
                       "Hai bạn cãi nhau"],
         "ket_chuong": "Đêm xuống, bóng cáo lướt qua hàng rào."},
    ],
}
FAKE_SUMMARY = {
    "chuong": 1,
    "tom_tat": "Gô gáy đánh thức cả làng, cãi nhau với Vàng.",
    "su_kien_chinh": ["Gô gáy lúc rạng sáng"],
    "trang_thai_nhan_vat": [{"ten": "Gô", "trang_thai": "Đang giận Vàng"}],
    "tinh_tiet": [
        {"noi_dung": "Bóng cáo lướt qua hàng rào", "trang_thai": "da_gieo"}],
}
FAKE_EDIT = {
    "van_de": [{"loai": "lap_tu", "mo_ta": "Cụm 'bỗng nhiên' lặp 3 lần",
                "vi_tri": "Đoạn Vàng tỉnh dậy"}],
    "ban_sua": " ".join(["chữ"] * 55),
    "tom_tat_sua": "Bỏ 2 lần 'bỗng nhiên'.",
}


class CapturingEditClient:
    """Client giả ghi lại prompt rồi trả báo cáo biên tập mẫu."""

    provider = "fake"
    model = "fake-model"

    def __init__(self):
        self.last_user = ""

    async def generate(self, system, user, expect_json=False,
                       temperature=0.7):
        self.last_user = user
        from app.llm.base import LLMResult  # noqa: E402
        return LLMResult(text=json.dumps(FAKE_EDIT, ensure_ascii=False),
                         prompt_tokens=10, completion_tokens=5,
                         model=self.model)

    async def generate_stream(self, system, user, temperature=0.7):
        yield {"delta": ""}
        yield {"usage": {"prompt_tokens": 0, "completion_tokens": 0}}


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'OK' if cond else 'FAIL'}] {name} {detail}")
    assert cond, f"{name} {detail}"


def test_bug0_env_fallback() -> None:
    """Lỗi 0: TRUYEN_* phải làm dự phòng khi không có ISTORY_*."""
    os.environ.pop("ISTORY_GEMINI_API_KEY", None)
    os.environ["TRUYEN_GEMINI_API_KEY"] = "key-cu-v0.2"
    try:
        check("TRUYEN_* làm dự phòng khi không có ISTORY_*",
              config._value("gemini_api_key") == "key-cu-v0.2")
        os.environ["ISTORY_GEMINI_API_KEY"] = "key-moi"
        check("ISTORY_* ưu tiên hơn TRUYEN_*",
              config._value("gemini_api_key") == "key-moi")
    finally:
        os.environ.pop("ISTORY_GEMINI_API_KEY", None)
        os.environ.pop("TRUYEN_GEMINI_API_KEY", None)


async def test_bug1_apply_edit_keeps_memory() -> None:
    """Lỗi 1: áp dụng bản sửa xong, chương phải còn trong bộ nhớ."""
    db.init_db(config.DB_PATH)
    project_id = db.create_project(
        config.DB_PATH, "Gô và Vàng", "Gà trống bị cáo bắt",
        "thiếu nhi", "hài hước", "ngan", 60, 3, "fake")
    db.update_project_json(config.DB_PATH, project_id, "premise_json",
                           FAKE_PREMISE)
    db.update_project_json(config.DB_PATH, project_id, "outline_json",
                           FAKE_OUTLINE)
    original = " ".join(["chữ"] * 60)
    db.save_chapter(config.DB_PATH, project_id, 1, "Tiếng gáy lúc rạng sáng",
                    "{}", original, 60)
    db.save_chapter_summary(config.DB_PATH, project_id, 1, FAKE_SUMMARY)
    check("trước khi sửa: chương 1 có trong bộ nhớ",
          len(db.get_summaries(config.DB_PATH, project_id)) == 1)
    # Áp dụng bản sửa qua đúng endpoint trong main.py.
    revised = " ".join(["sửa"] * 55)
    result = apply_edit(project_id, 1, ApplyEditRequest(content=revised))
    check("apply_edit lưu thành version mới",
          result["chapter_id"] > 0 and result["word_count"] == 55)
    summaries = db.get_summaries(config.DB_PATH, project_id)
    check("sau khi áp dụng bản sửa: chương 1 vẫn còn trong bộ nhớ",
          len(summaries) == 1 and summaries[0]["chuong"] == 1
          and summaries[0]["tom_tat"] == FAKE_SUMMARY["tom_tat"])


def test_bug2_resolved_thread_not_open() -> None:
    """Lỗi 2: tình tiết đã giải quyết không được báo là chưa giải quyết."""
    summaries = [
        {"chuong": 1, "tom_tat": "Gô gáy, cãi nhau với Vàng.",
         "su_kien_chinh": [], "trang_thai_nhan_vat": [],
         "tinh_tiet": [{"noi_dung": "Bóng cáo lướt qua hàng rào",
                        "trang_thai": "da_gieo"}]},
        {"chuong": 2, "tom_tat": "Vàng đuổi theo cáo nhưng mất dấu.",
         "su_kien_chinh": [], "trang_thai_nhan_vat": [],
         "tinh_tiet": [
             {"noi_dung": "Bóng cáo lướt qua hàng rào",
              "trang_thai": "da_giai_quyet"},
             {"noi_dung": "Vàng mất dấu cáo ở bờ sông",
              "trang_thai": "da_gieo"}]},
    ]
    from app.pipeline import memory as memory_mod  # noqa: E402
    context = memory_mod.build_previous_context(summaries)
    check("tình tiết đã giải quyết không còn trong context",
          "Bóng cáo lướt qua hàng rào" not in context, f"({context!r})")
    check("tình tiết chưa giải quyết vẫn còn trong context",
          "Vàng mất dấu cáo ở bờ sông" in context)
    # Cùng một tình tiết gieo ở 2 chương thì chỉ liệt kê một lần.
    summaries2 = [
        {"chuong": 1, "tom_tat": "x", "su_kien_chinh": [],
         "trang_thai_nhan_vat": [],
         "tinh_tiet": [{"noi_dung": "Chiếc chuông bạc bí ẩn",
                        "trang_thai": "da_gieo"}]},
        {"chuong": 2, "tom_tat": "y", "su_kien_chinh": [],
         "trang_thai_nhan_vat": [],
         "tinh_tiet": [{"noi_dung": "Chiếc chuông bạc bí ẩn",
                        "trang_thai": "da_gieo"}]},
    ]
    context2 = memory_mod.build_previous_context(summaries2)
    check("tình tiết mở trùng nhau chỉ liệt kê một lần",
          context2.count("Chiếc chuông bạc bí ẩn") == 1)


async def test_bug3_edit_receives_premise() -> None:
    """Lỗi 3: prompt biên tập phải nhận được premise."""
    from app.models import ChapterOutlineItem, Premise  # noqa: E402
    from app.pipeline import edit as edit_mod  # noqa: E402
    from app.pipeline.prompts import load_prompt, render  # noqa: E402
    client = CapturingEditClient()
    premise = Premise(**FAKE_PREMISE)
    chapter = ChapterOutlineItem(**FAKE_OUTLINE["chapters"][0])
    report = await edit_mod.run_edit(
        client, config.DB_PATH, 1, None, "", chapter, "nội dung chương",
        premise=premise)
    check("biên tập vẫn trả báo cáo", report.ban_sua != "")
    check("prompt biên tập chứa logline premise",
          "Gà trống Gô bị cáo bắt" in client.last_user)
    check("prompt biên tập chứa chủ đề premise",
          "Tình bạn và lòng dũng cảm" in client.last_user)
    check("prompt biên tập chứa giọng văn premise",
          "hài hước, ấm áp" in client.last_user)
    text = render(load_prompt("edit"), bible_json="{}",
                  tom_tat_truoc="", chuong_json="{}",
                  noi_dung_chuong="x", premise_json="{}",
                  outline_cac_chuong_sau="[]")
    check("prompt edit render đủ biến (kể cả premise)", "{{" not in text)


async def test_bug4_truncation_reported() -> None:
    """Lỗi 4: chương bị cắt cụt do giới hạn token phải được báo rõ."""
    import httpx  # noqa: E402
    from app.llm import deepseek as ds_mod  # noqa: E402
    from app.llm import gemini as gm_mod  # noqa: E402
    from app.llm.base import LLMResult, make_client as real_make_client  # noqa: E402
    from app.pipeline import draft as draft_mod  # noqa: E402
    from app.pipeline.jsoncall import call_json  # noqa: E402

    # --- Gemini stream: chunk cuối finishReason MAX_TOKENS ---
    gemini_sse = (
        'data: {"candidates": [{"content": {"parts": [{"text": "chữ "}]},'
        ' "finishReason": "STOP"}], "usageMetadata": {"promptTokenCount": 5,'
        ' "candidatesTokenCount": 3}}\n'
        'data: {"candidates": [{"finishReason": "MAX_TOKENS"}],'
        ' "usageMetadata": {"promptTokenCount": 5,'
        ' "candidatesTokenCount": 50}}\n'
    )
    gm_mod.make_client = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, content=gemini_sse.encode())))
    try:
        client = gm_mod.GeminiClient("key-gia", "fake-model", min_interval=0)
        events = [e async for e in client.generate_stream("sys", "user")]
        check("Gemini stream báo truncated khi MAX_TOKENS",
              any(e.get("truncated") for e in events))
        check("Gemini stream vẫn trả delta trước khi cắt",
              any(e.get("delta") == "chữ " for e in events))
        # generate() cũng phải gắn cờ truncated.
        gm_mod.make_client = lambda timeout: httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, json={
                    "candidates": [{"content": {"parts": [{"text": "{}"}]},
                                    "finishReason": "MAX_TOKENS"}],
                    "usageMetadata": {"promptTokenCount": 5,
                                      "candidatesTokenCount": 50}})))
        result = await client.generate("sys", "user", expect_json=True)
        check("Gemini generate gắn cờ truncated khi MAX_TOKENS",
              result.truncated is True)
    finally:
        gm_mod.make_client = real_make_client

    # --- DeepSeek stream: chunk cuối finish_reason "length" ---
    ds_sse = (
        'data: {"choices": [{"delta": {"content": "chữ "},'
        ' "finish_reason": null}]}\n'
        'data: {"choices": [{"delta": {}, "finish_reason": "length"}],'
        ' "usage": {"promptTokenCount": 5, "completion_tokens": 50}}\n'
    )
    ds_mod.make_client = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, content=ds_sse.encode())))
    try:
        ds_client = ds_mod.DeepSeekClient("key-gia", "fake-model")
        events = [e async for e in ds_client.generate_stream("sys", "user")]
        check("DeepSeek stream báo truncated khi finish_reason=length",
              any(e.get("truncated") for e in events))
        ds_mod.make_client = lambda timeout: httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, json={
                    "choices": [{"message": {"content": "{}"},
                                 "finish_reason": "length"}],
                    "usage": {"prompt_tokens": 5,
                              "completion_tokens": 50}})))
        result = await ds_client.generate("sys", "user", expect_json=True)
        check("DeepSeek generate gắn cờ truncated khi finish_reason=length",
              result.truncated is True)
    finally:
        ds_mod.make_client = real_make_client

    # --- JSON bị cắt cụt: không tự sửa vô ích, báo rõ ngay ---
    class TruncatedJsonClient:
        provider = "fake"
        model = "fake-model"

        async def generate(self, system, user, expect_json=False,
                           temperature=0.7):
            return LLMResult(text='{"logline": "dở dang', truncated=True,
                             prompt_tokens=5, completion_tokens=50,
                             model=self.model)

        async def generate_stream(self, system, user, temperature=0.7):
            yield {"delta": ""}
            yield {"usage": {"prompt_tokens": 0, "completion_tokens": 0}}

    from app.models import Premise  # noqa: E402
    try:
        await call_json(TruncatedJsonClient(), "prompt", Premise,
                        config.DB_PATH, 1, "buoc_test")
        check("call_json báo rõ khi JSON bị cắt cụt", False)
    except ValueError as exc:
        check("call_json báo rõ khi JSON bị cắt cụt",
              "cắt cụt" in str(exc), f"({exc})")

    # --- Viết chương: stream bị cắt -> done có cờ truncated + warning ---
    class TruncatingStreamClient:
        provider = "fake"
        model = "fake-model"

        async def generate(self, system, user, expect_json=False,
                           temperature=0.7):
            return LLMResult(text="ok", prompt_tokens=5,
                             completion_tokens=2, model=self.model)

        async def generate_stream(self, system, user, temperature=0.7):
            text = " ".join(["chữ"] * 55)
            for i in range(0, len(text), 10):
                yield {"delta": text[i:i + 10]}
            yield {"truncated": True, "finish_reason": "MAX_TOKENS"}
            yield {"usage": {"prompt_tokens": 50, "completion_tokens": 30}}

    from app.models import BeatSheet, ChapterOutlineItem  # noqa: E402
    premise = Premise(**FAKE_PREMISE)
    chapter = ChapterOutlineItem(**FAKE_OUTLINE["chapters"][0])
    sheet = BeatSheet(chuong=1, tieu_de_chuong="Tiếng gáy lúc rạng sáng",
                      canh=[{"so_canh": i, "tieu_de": f"Cảnh {i}",
                             "muc_tieu": f"Mục tiêu {i}",
                             "dien_bien": f"Diễn biến cảnh {i}.",
                             "nhan_vat": ["Gô", "Vàng"]}
                            for i in range(1, 6)])
    events = []
    async for event in draft_mod.draft_chapter_stream(
            TruncatingStreamClient(), config.DB_PATH, 1, premise, chapter,
            sheet, target_words=60):
        events.append(event)
    done = [e["done"] for e in events if "done" in e][0]
    check("draft done gắn cờ truncated khi stream bị cắt",
          done.get("truncated") is True)
    warnings = [e["warning"] for e in events if "warning" in e]
    check("draft yield cảnh báo cắt cụt cho UI",
          len(warnings) == 1 and "cắt cụt" in warnings[0])


async def test_bug5_short_revision_rejected() -> None:
    """Lỗi 5: bản sửa ngắn bất thường không được tự điền/lưu."""
    from fastapi import HTTPException  # noqa: E402
    db.init_db(config.DB_PATH)
    project_id = db.create_project(
        config.DB_PATH, "Gô và Vàng", "Gà trống bị cáo bắt",
        "thiếu nhi", "hài hước", "ngan", 200, 3, "fake")
    db.update_project_json(config.DB_PATH, project_id, "premise_json",
                           FAKE_PREMISE)
    db.update_project_json(config.DB_PATH, project_id, "outline_json",
                           FAKE_OUTLINE)
    original = " ".join(["chữ"] * 200)
    db.save_chapter(config.DB_PATH, project_id, 1, "Tiếng gáy lúc rạng sáng",
                    "{}", original, 200)
    try:
        apply_edit(project_id, 1,
                   ApplyEditRequest(content=" ".join(["sửa"] * 55)))
        check("apply_edit từ chối bản sửa quá ngắn (55/200 từ)", False)
    except HTTPException as exc:
        check("apply_edit từ chối bản sửa quá ngắn (55/200 từ)",
              exc.status_code == 400 and "quá ngắn" in str(exc.detail),
              f"({exc.detail})")
    result = apply_edit(project_id, 1,
                        ApplyEditRequest(content=" ".join(["sửa"] * 150)))
    check("apply_edit chấp nhận bản sửa đủ dài (150/200 từ)",
          result["word_count"] == 150)


async def test_bug6_stream_retry() -> None:
    """Lỗi 6: streaming thử lại khi 429, backoff 429 dài hơn 1-2 giây."""
    import httpx  # noqa: E402
    from app.llm import base as base_mod  # noqa: E402
    from app.llm import deepseek as ds_mod  # noqa: E402
    from app.llm import gemini as gm_mod  # noqa: E402
    from app.llm.base import ApiError  # noqa: E402

    # Ghi lại thời gian chờ thay vì ngủ thật (để test chạy nhanh).
    recorded: list[float] = []
    real_sleep = asyncio.sleep

    async def fake_sleep(delay: float) -> None:
        recorded.append(delay)

    base_mod.asyncio.sleep = fake_sleep  # type: ignore[method-assign]
    try:
        # with_retry: 429 chờ 5s rồi 10s; lỗi 500 giữ 1s rồi 2s.
        calls = {"n": 0}

        async def flaky_429():
            calls["n"] += 1
            if calls["n"] < 3:
                raise ApiError(429, "rate limit")
            return "ok"

        result = await base_mod.with_retry(flaky_429)
        check("with_retry thử lại 429 rồi thành công",
              result == "ok" and calls["n"] == 3)
        check("thử lại 429 chờ 5s rồi 10s (không phải 1-2s)",
              recorded == [5, 10], f"({recorded})")
        recorded.clear()
        calls["n"] = 0

        async def flaky_500():
            calls["n"] += 1
            if calls["n"] < 3:
                raise ApiError(500, "server error")
            return "ok"

        await base_mod.with_retry(flaky_500)
        check("thử lại lỗi 500 giữ backoff 1s rồi 2s",
              recorded == [1, 2], f"({recorded})")
    finally:
        base_mod.asyncio.sleep = real_sleep  # type: ignore[method-assign]

    # generate_stream: 429 hai lần rồi thành công -> vẫn nhận đủ chữ.
    attempts = {"n": 0}
    sse_ok = ('data: {"candidates": [{"content": {"parts": [{"text": "chữ "}]},'
              ' "finishReason": "STOP"}], "usageMetadata": {"promptTokenCount": 5,'
              ' "candidatesTokenCount": 3}}\n')

    def gemini_handler(req):
        attempts["n"] += 1
        if attempts["n"] < 3:
            return httpx.Response(429, content=b"rate limit")
        return httpx.Response(200, content=sse_ok.encode())

    gm_mod.make_client = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(gemini_handler))
    try:
        base_mod.asyncio.sleep = fake_sleep  # type: ignore[method-assign]
        client = gm_mod.GeminiClient("key-gia", "fake-model", min_interval=0)
        events = [e async for e in client.generate_stream("sys", "user")]
        check("Gemini stream thử lại sau 429 và nhận đủ chữ",
              any(e.get("delta") == "chữ " for e in events)
              and attempts["n"] == 3)
    finally:
        gm_mod.make_client = base_mod.make_client
        base_mod.asyncio.sleep = real_sleep  # type: ignore[method-assign]

    # 429 cả 3 lần thì báo lỗi (không lặp vô hạn).
    ds_mod.make_client = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(429, content=b"rate limit")))
    try:
        base_mod.asyncio.sleep = fake_sleep  # type: ignore[method-assign]
        ds_client = ds_mod.DeepSeekClient("key-gia", "fake-model")
        try:
            [e async for e in ds_client.generate_stream("sys", "user")]
            check("DeepSeek stream 429 cả 3 lần thì báo lỗi", False)
        except ApiError as exc:
            check("DeepSeek stream 429 cả 3 lần thì báo lỗi",
                  exc.status == 429)
    finally:
        ds_mod.make_client = base_mod.make_client
        base_mod.asyncio.sleep = real_sleep  # type: ignore[method-assign]

    # Đã có chữ rồi mới lỗi thì KHÔNG thử lại (tránh trùng chữ).
    client2 = gm_mod.GeminiClient("key-gia", "fake-model", min_interval=0)

    async def failing_inner(system, user, temperature=0.7):
        yield {"delta": "chữ "}
        raise ApiError(429, "rate limit")

    client2._stream_inner = failing_inner  # type: ignore[method-assign]
    try:
        events = []
        try:
            async for e in client2.generate_stream("sys", "user"):
                events.append(e)
        except ApiError as exc:
            check("lỗi giữa stream không thử lại (không trùng chữ)",
                  exc.status == 429
                  and [e for e in events if "delta" in e] == [{"delta": "chữ "}])
        else:
            check("lỗi giữa stream không thử lại (không trùng chữ)", False)
    finally:
        pass


async def test_bug7_deepseek_include_usage() -> None:
    """Lỗi 7a: DeepSeek stream phải gửi stream_options.include_usage
    để log được token."""
    import httpx  # noqa: E402
    from app.llm import deepseek as ds_mod  # noqa: E402
    from app.llm.base import make_client as real_make_client  # noqa: E402
    captured: dict = {}
    ds_sse = (
        'data: {"choices": [{"delta": {"content": "chữ "},'
        ' "finish_reason": null}]}\n'
        'data: {"choices": [{"delta": {}, "finish_reason": "stop"}],'
        ' "usage": {"prompt_tokens": 5, "completion_tokens": 50}}\n'
        'data: [DONE]\n'
    )

    def handler(req):
        captured["body"] = json.loads(req.content.decode())
        return httpx.Response(200, content=ds_sse.encode())

    ds_mod.make_client = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(handler))
    try:
        client = ds_mod.DeepSeekClient("key-gia", "fake-model")
        events = [e async for e in client.generate_stream("sys", "user")]
        check("DeepSeek stream gửi stream_options.include_usage",
              captured["body"].get("stream_options", {}).get("include_usage")
              is True, f"({captured.get('body')})")
        usage = [e["usage"] for e in events if "usage" in e]
        check("DeepSeek stream log đủ token nhờ include_usage",
              len(usage) == 1 and usage[0]["prompt_tokens"] == 5
              and usage[0]["completion_tokens"] == 50, f"({usage})")
    finally:
        ds_mod.make_client = real_make_client


async def main() -> None:
    test_bug0_env_fallback()
    await test_bug1_apply_edit_keeps_memory()
    test_bug2_resolved_thread_not_open()
    await test_bug3_edit_receives_premise()
    await test_bug4_truncation_reported()
    await test_bug5_short_revision_rejected()
    await test_bug6_stream_retry()
    await test_bug7_deepseek_include_usage()
    print("\nTất cả test v0.2.2 đều đạt.")


if __name__ == "__main__":
    asyncio.run(main())
