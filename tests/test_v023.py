"""Test đợt v0.2.3 — 7 mục theo review của Claude trên tag v0.2.2.

Chạy offline với client giả / httpx MockTransport (không gọi API thật).
Mỗi mục có test tái hiện trước (FAIL khi chưa sửa, PASS sau khi sửa).
Chạy:
    python tests/test_v023.py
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
from app.llm.base import LLMResult  # noqa: E402
from app.models import BeatSheet, ChapterOutlineItem, Premise  # noqa: E402
from app.pipeline import draft as draft_mod  # noqa: E402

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


def make_sheet() -> BeatSheet:
    return BeatSheet(
        chuong=1, tieu_de_chuong="Tiếng gáy lúc rạng sáng",
        canh=[{"so_canh": i, "tieu_de": f"Cảnh {i}",
               "muc_tieu": f"Mục tiêu {i}",
               "dien_bien": f"Diễn biến cảnh {i}.",
               "nhan_vat": ["Gô", "Vàng"]}
              for i in range(1, 6)])


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'OK' if cond else 'FAIL'}] {name} {detail}")
    assert cond, f"{name} {detail}"


class TruncatingDraftClient:
    """Client giả: stream 55 từ rồi bị cắt (MAX_TOKENS)."""

    provider = "fake"
    model = "fake-model"

    def __init__(self):
        self.stream_calls = 0

    async def generate(self, system, user, expect_json=False,
                       temperature=0.7):
        # Dùng cho run_summary: trả tóm tắt mẫu hợp lệ.
        return LLMResult(
            text=json.dumps(FAKE_SUMMARY, ensure_ascii=False),
            prompt_tokens=5, completion_tokens=5, model=self.model)

    async def generate_stream(self, system, user, temperature=0.7):
        self.stream_calls += 1
        text = " ".join(["chữ"] * 55)
        for i in range(0, len(text), 10):
            yield {"delta": text[i:i + 10]}
        yield {"truncated": True, "finish_reason": "MAX_TOKENS"}
        yield {"usage": {"prompt_tokens": 50, "completion_tokens": 30}}


class CleanDraftClient(TruncatingDraftClient):
    """Client giả: stream 55 từ, không bị cắt."""

    async def generate_stream(self, system, user, temperature=0.7):
        self.stream_calls += 1
        text = " ".join(["chữ"] * 55)
        for i in range(0, len(text), 10):
            yield {"delta": text[i:i + 10]}
        yield {"usage": {"prompt_tokens": 50, "completion_tokens": 30}}


async def test_item2_no_repair_when_truncated() -> None:
    """Mục 2a: chương bị cắt thì không gọi lại bước sửa độ dài."""
    db.init_db(config.DB_PATH)
    premise = Premise(**FAKE_PREMISE)
    chapter = ChapterOutlineItem(**FAKE_OUTLINE["chapters"][0])
    client = TruncatingDraftClient()
    events = []
    async for event in draft_mod.draft_chapter_stream(
            client, config.DB_PATH, 1, premise, chapter,
            make_sheet(), target_words=200):
        events.append(event)
    done = [e["done"] for e in events if "done" in e][0]
    check("chương bị cắt thì chỉ gọi stream 1 lần (không sửa độ dài)",
          client.stream_calls == 1, f"({client.stream_calls} lần)")
    check("done gắn cờ truncated", done.get("truncated") is True)
    check("done không đánh dấu đã sửa độ dài",
          done.get("repaired") is False)
    warnings = [e["warning"] for e in events if "warning" in e]
    check("vẫn yield cảnh báo cắt cụt cho UI",
          len(warnings) == 1 and "cắt cụt" in warnings[0])
    check("không yield sự kiện note sửa độ dài",
          not any("note" in e for e in events))


def _setup_project_for_endpoint(target_words: int) -> int:
    db.init_db(config.DB_PATH)
    project_id = db.create_project(
        config.DB_PATH, "Gô và Vàng", "Gà trống bị cáo bắt",
        "thiếu nhi", "hài hước", "ngan", target_words, 1, "fake")
    db.update_project_json(config.DB_PATH, project_id, "premise_json",
                           FAKE_PREMISE)
    db.update_project_json(config.DB_PATH, project_id, "outline_json",
                           FAKE_OUTLINE)
    return project_id


def _collect_sse_events(project_id: int, client) -> list[dict]:
    """Gọi endpoint draft qua TestClient, thu các event SSE."""
    from fastapi.testclient import TestClient  # noqa: E402
    import app.main as main_mod  # noqa: E402
    main_mod.get_client = lambda provider: client  # noqa: E402
    try:
        with TestClient(main_mod.app) as tc:
            with tc.stream(
                    "POST",
                    f"/api/projects/{project_id}/chapters/1/draft",
                    json={"beats": make_sheet().model_dump()}) as resp:
                assert resp.status_code == 200, \
                    f"draft endpoint lỗi {resp.status_code}: {resp.text[:200]}"
                events = []
                for line in resp.iter_lines():
                    if line.startswith("data:"):
                        events.append(json.loads(line[5:].strip()))
                return events
    finally:
        import app.llm.factory as factory_mod  # noqa: E402
        main_mod.get_client = factory_mod.get_client  # noqa: E402


def test_item2_no_summary_when_truncated() -> None:
    """Mục 2b: bản cụt không được tóm tắt vào bộ nhớ (endpoint draft)."""
    project_id = _setup_project_for_endpoint(200)
    events = _collect_sse_events(project_id, TruncatingDraftClient())
    check("endpoint draft không trả sự kiện memory khi chương bị cắt",
          not any("memory" in e for e in events),
          f"({[list(e) for e in events]})")
    check("endpoint draft báo rõ đã bỏ qua tóm tắt bộ nhớ",
          any("memory_skipped" in e for e in events))
    summaries = db.get_summaries(config.DB_PATH, project_id)
    check("bản cụt không được lưu tóm tắt vào bộ nhớ",
          len(summaries) == 0, f"({len(summaries)} tóm tắt)")
    chapters = db.list_chapters(config.DB_PATH, project_id)
    check("bản cụt vẫn được lưu làm chương (không mất chương)",
          len(chapters) == 1 and chapters[0]["word_count"] == 55)

    # Đối chứng: chương không bị cắt thì vẫn tóm tắt vào bộ nhớ.
    project_id2 = _setup_project_for_endpoint(60)
    events2 = _collect_sse_events(project_id2, CleanDraftClient())
    check("chương không bị cắt vẫn trả sự kiện memory",
          any("memory" in e for e in events2))
    summaries2 = db.get_summaries(config.DB_PATH, project_id2)
    check("chương không bị cắt vẫn được lưu tóm tắt",
          len(summaries2) == 1 and summaries2[0]["chuong"] == 1)


def test_item3_max_tokens_config() -> None:
    """Mục 3a: max tokens có trong cấu hình, mặc định cao, kẹp đúng giới
    hạn từng provider, có dự phòng TRUYEN_*."""
    keys = ["ISTORY_GEMINI_MAX_OUTPUT_TOKENS", "TRUYEN_GEMINI_MAX_OUTPUT_TOKENS",
            "ISTORY_DEEPSEEK_MAX_TOKENS", "TRUYEN_DEEPSEEK_MAX_TOKENS"]
    saved = {k: os.environ.get(k) for k in keys}
    try:
        for k in keys:
            os.environ.pop(k, None)
        check("mặc định Gemini maxOutputTokens là 32768",
              config.max_output_tokens("gemini") == 32768)
        check("mặc định DeepSeek max_tokens là 32768",
              config.max_output_tokens("deepseek") == 32768)
        os.environ["ISTORY_GEMINI_MAX_OUTPUT_TOKENS"] = "40000"
        check("ISTORY_GEMINI_MAX_OUTPUT_TOKENS được dùng",
              config.max_output_tokens("gemini") == 40000)
        os.environ.pop("ISTORY_GEMINI_MAX_OUTPUT_TOKENS", None)
        os.environ["TRUYEN_GEMINI_MAX_OUTPUT_TOKENS"] = "20000"
        check("TRUYEN_* làm dự phòng cho max tokens",
              config.max_output_tokens("gemini") == 20000)
        os.environ["ISTORY_GEMINI_MAX_OUTPUT_TOKENS"] = "40000"
        check("ISTORY_* ưu tiên hơn TRUYEN_*",
              config.max_output_tokens("gemini") == 40000)
        os.environ["ISTORY_DEEPSEEK_MAX_TOKENS"] = "999999"
        check("DeepSeek kẹp về tối đa 384000",
              config.max_output_tokens("deepseek") == 384000)
        os.environ["ISTORY_GEMINI_MAX_OUTPUT_TOKENS"] = "999999"
        check("Gemini kẹp về tối đa 65536",
              config.max_output_tokens("gemini") == 65536)
        os.environ["ISTORY_GEMINI_MAX_OUTPUT_TOKENS"] = "abc"
        check("giá trị max tokens lỗi chữ thì về mặc định",
              config.max_output_tokens("gemini") == 32768)
        os.environ["ISTORY_GEMINI_MAX_OUTPUT_TOKENS"] = "0"
        check("giá trị max tokens 0 thì về mặc định",
              config.max_output_tokens("gemini") == 32768)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


async def test_item3_clients_use_configured_max() -> None:
    """Mục 3b: client gửi đúng max tokens đã cấu hình (cả generate và
    stream); factory truyền giá trị từ config."""
    import httpx  # noqa: E402
    from app.llm import deepseek as ds_mod  # noqa: E402
    from app.llm import gemini as gm_mod  # noqa: E402
    from app.llm.base import make_client as real_make_client  # noqa: E402

    # Gemini generate() với max_output_tokens truyền vào.
    captured: dict = {}

    def gemini_handler(req):
        captured["body"] = json.loads(req.content.decode())
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": "{}"}]},
                            "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 5,
                              "candidatesTokenCount": 50}})

    gm_mod.make_client = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(gemini_handler))
    try:
        client = gm_mod.GeminiClient("key-gia", "fake-model",
                                     min_interval=0, max_output_tokens=12345)
        await client.generate("sys", "user", expect_json=True)
        check("Gemini generate gửi maxOutputTokens đã cấu hình",
              captured["body"]["generationConfig"]["maxOutputTokens"]
              == 12345, f"({captured.get('body')})")
    finally:
        gm_mod.make_client = real_make_client

    # Gemini stream cũng dùng cùng giới hạn.
    gm_sse = ('data: {"candidates": [{"content": {"parts": [{"text": "x"}]},'
              ' "finishReason": "STOP"}], "usageMetadata": '
              '{"promptTokenCount": 5, "candidatesTokenCount": 3}}\n')
    gm_mod.make_client = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, content=gm_sse.encode())))
    try:
        captured.clear()
        gm_mod.make_client = lambda timeout: httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda req: (captured.__setitem__(
                    "body", json.loads(req.content.decode())),
                    httpx.Response(200, content=gm_sse.encode()))[1]))
        client = gm_mod.GeminiClient("key-gia", "fake-model",
                                     min_interval=0, max_output_tokens=22222)
        [e async for e in client.generate_stream("sys", "user")]
        check("Gemini stream gửi maxOutputTokens đã cấu hình",
              captured["body"]["generationConfig"]["maxOutputTokens"]
              == 22222, f"({captured.get('body')})")
    finally:
        gm_mod.make_client = real_make_client

    # DeepSeek generate() với max_tokens truyền vào.
    def ds_handler(req):
        captured["body"] = json.loads(req.content.decode())
        return httpx.Response(200, json={
            "choices": [{"message": {"content": "{}"},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 50}})

    ds_mod.make_client = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(ds_handler))
    try:
        ds_client = ds_mod.DeepSeekClient("key-gia", "fake-model",
                                          max_tokens=7000)
        await ds_client.generate("sys", "user", expect_json=True)
        check("DeepSeek generate gửi max_tokens đã cấu hình",
              captured["body"]["max_tokens"] == 7000,
              f"({captured.get('body')})")
    finally:
        ds_mod.make_client = real_make_client

    # Factory truyền giá trị từ config vào client.
    saved_key = os.environ.get("ISTORY_GEMINI_API_KEY")
    saved_max = os.environ.get("ISTORY_GEMINI_MAX_OUTPUT_TOKENS")
    try:
        os.environ["ISTORY_GEMINI_API_KEY"] = "key-gia"
        os.environ["ISTORY_GEMINI_MAX_OUTPUT_TOKENS"] = "40000"
        from app.llm import factory as factory_mod  # noqa: E402
        fclient = factory_mod.get_client("gemini")
        check("factory truyền maxOutputTokens từ config vào client",
              getattr(fclient, "max_output_tokens", None) == 40000,
              f"({getattr(fclient, 'max_output_tokens', None)})")
    finally:
        if saved_key is None:
            os.environ.pop("ISTORY_GEMINI_API_KEY", None)
        else:
            os.environ["ISTORY_GEMINI_API_KEY"] = saved_key
        if saved_max is None:
            os.environ.pop("ISTORY_GEMINI_MAX_OUTPUT_TOKENS", None)
        else:
            os.environ["ISTORY_GEMINI_MAX_OUTPUT_TOKENS"] = saved_max


async def test_item4_shared_pacing_and_retry_after() -> None:
    """Mục 4: giãn cách Gemini dùng chung cho mọi client (không theo từng
    client), 429 đọc header Retry-After để chờ đúng thời gian."""
    from app.llm import base as base_mod  # noqa: E402
    from app.llm import gemini as gm_mod  # noqa: E402
    from app.llm.base import ApiError, parse_retry_after  # noqa: E402

    real_sleep = asyncio.sleep

    # --- 4a: hai client khác nhau vẫn chung một đồng hồ giãn cách ---
    class FakeClock:
        def __init__(self):
            self.now = 1000.0

        def time(self):
            return self.now

    recorded: list[float] = []

    async def fake_sleep(delay: float) -> None:
        recorded.append(delay)

    real_time = gm_mod.time
    fake_clock = FakeClock()
    try:
        gm_mod.time = fake_clock  # type: ignore[method-assign]
        gm_mod.asyncio.sleep = fake_sleep  # type: ignore[method-assign]
        gm_mod._LAST_CALL = 0.0
        c1 = gm_mod.GeminiClient("k", "m", min_interval=5.0)
        c2 = gm_mod.GeminiClient("k", "m", min_interval=5.0)
        await c1._pace()
        check("client Gemini đầu tiên không phải chờ giãn cách",
              recorded == [], f"({recorded})")
        await c2._pace()
        check("client Gemini thứ hai chờ đủ 5s (chung đồng hồ)",
              recorded == [5], f"({recorded})")
    finally:
        gm_mod.time = real_time  # type: ignore[method-assign]
        gm_mod.asyncio.sleep = real_sleep  # type: ignore[method-assign]
        gm_mod._LAST_CALL = 0.0

    # --- 4b: parse Retry-After ---
    check("parse Retry-After dạng giây",
          parse_retry_after({"retry-after": "120"}) == 120.0)
    check("không có Retry-After thì None",
          parse_retry_after({}) is None)
    check("Retry-After lỗi chữ thì None",
          parse_retry_after({"Retry-After": "abc"}) is None)

    # --- 4c: with_retry chờ đúng Retry-After khi 429 ---
    recorded.clear()
    base_mod.asyncio.sleep = fake_sleep  # type: ignore[method-assign]
    try:
        calls = {"n": 0}

        async def flaky():
            calls["n"] += 1
            if calls["n"] < 3:
                raise ApiError(429, "rate limit", retry_after=2.0)
            return "ok"

        result = await base_mod.with_retry(flaky)
        check("with_retry chờ đúng Retry-After (2s, 2s) khi 429",
              result == "ok" and recorded == [2.0, 2.0], f"({recorded})")
        recorded.clear()
        calls["n"] = 0

        async def flaky_no_header():
            calls["n"] += 1
            if calls["n"] < 3:
                raise ApiError(429, "rate limit")
            return "ok"

        await base_mod.with_retry(flaky_no_header)
        check("429 không có Retry-After thì chờ 5s rồi 10s như cũ",
              recorded == [5, 10], f"({recorded})")
    finally:
        base_mod.asyncio.sleep = real_sleep  # type: ignore[method-assign]

    # --- 4d: stream 429 kèm header Retry-After thì chờ đúng số giây ---
    import httpx  # noqa: E402
    from app.llm.base import make_client as real_make_client  # noqa: E402
    attempts = {"n": 0}
    sse_ok = ('data: {"candidates": [{"content": {"parts": [{"text": "chữ "}]},'
              ' "finishReason": "STOP"}], "usageMetadata": {"promptTokenCount": 5,'
              ' "candidatesTokenCount": 3}}\n')

    def handler(req):
        attempts["n"] += 1
        if attempts["n"] < 3:
            return httpx.Response(429, headers={"Retry-After": "3"},
                                  content=b"rate limit")
        return httpx.Response(200, content=sse_ok.encode())

    gm_mod.make_client = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(handler))
    try:
        recorded.clear()
        base_mod.asyncio.sleep = fake_sleep  # type: ignore[method-assign]
        gm_mod._LAST_CALL = 0.0
        client = gm_mod.GeminiClient("key-gia", "fake-model", min_interval=0)
        events = [e async for e in client.generate_stream("sys", "user")]
        check("Gemini stream chờ đúng Retry-After 3s mỗi lần 429",
              recorded == [3, 3], f"({recorded})")
        check("Gemini stream thử lại sau 429 và nhận đủ chữ",
              any(e.get("delta") == "chữ " for e in events)
              and attempts["n"] == 3)
    finally:
        gm_mod.make_client = real_make_client
        base_mod.asyncio.sleep = real_sleep  # type: ignore[method-assign]
        gm_mod._LAST_CALL = 0.0


def test_item5_apply_edit_force() -> None:
    """Mục 5a: apply-edit cho phép force khi người dùng tự sửa tay."""
    from fastapi import HTTPException  # noqa: E402
    from app.main import ApplyEditRequest, apply_edit  # noqa: E402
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
    short = " ".join(["sửa"] * 55)
    try:
        apply_edit(project_id, 1, ApplyEditRequest(content=short))
        check("không force: vẫn từ chối bản sửa quá ngắn (55/200 từ)",
              False)
    except HTTPException as exc:
        check("không force: vẫn từ chối bản sửa quá ngắn (55/200 từ)",
              exc.status_code == 400 and "quá ngắn" in str(exc.detail),
              f"({exc.detail})")
    result = apply_edit(
        project_id, 1, ApplyEditRequest(content=short, force=True))
    check("force=true: lưu được bản người dùng tự sửa tay (55 từ)",
          result["word_count"] == 55 and result["chapter_id"] > 0)


def test_item6_dotenv_loaded() -> None:
    """Mục 6: file .env được nạp bằng load_dotenv (không ghi đè biến môi
    trường đã có). Chạy trong thư mục tạm với bản sao config.py để không
    chạm vào file .env thật (nếu có) trong thư mục tool."""
    import shutil  # noqa: E402
    import subprocess  # noqa: E402
    proj_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tmp = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(tmp, "app"))
        shutil.copy(os.path.join(proj_dir, "app", "config.py"),
                    os.path.join(tmp, "app", "config.py"))
        shutil.copy(os.path.join(proj_dir, "app", "__init__.py"),
                    os.path.join(tmp, "app", "__init__.py"))
        with open(os.path.join(tmp, ".env"), "w", encoding="utf-8") as f:
            f.write("ISTORY_GEMINI_API_KEY=key-tu-file-env\n")
            f.write("TRUYEN_DEEPSEEK_API_KEY=key-cu-tu-file-env\n")
        code = (
            "import sys; sys.path.insert(0, %r);"
            "from app import config;"
            "print(config._value('gemini_api_key'));"
            "print(config._value('deepseek_api_key'))" % tmp
        )
        base_env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("ISTORY_", "TRUYEN_"))}
        proc = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True,
            env=base_env, cwd=tmp)
        check("config trong thư mục tạm chạy được",
              proc.returncode == 0, f"({proc.stderr[:300]})")
        check("key Gemini đọc từ file .env",
              "key-tu-file-env" in proc.stdout, f"({proc.stdout!r})")
        check("key DeepSeek đọc từ file .env qua dự phòng TRUYEN_*",
              "key-cu-tu-file-env" in proc.stdout, f"({proc.stdout!r})")
        # Biến môi trường đã có sẵn không bị .env ghi đè.
        env2 = dict(base_env)
        env2["ISTORY_GEMINI_API_KEY"] = "key-tu-moi-truong"
        proc2 = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True,
            env=env2, cwd=tmp)
        check("biến môi trường có sẵn không bị .env ghi đè",
              "key-tu-moi-truong" in proc2.stdout
              and "key-tu-file-env" not in proc2.stdout,
              f"({proc2.stdout!r})")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_item7_open_threads_from_latest_summary() -> None:
    """Mục 7: tình tiết chưa giải quyết chỉ lấy từ tóm tắt mới nhất."""
    from app.pipeline import memory as memory_mod  # noqa: E402
    summaries = [
        {"chuong": 1, "tom_tat": "Gô gáy, cãi nhau với Vàng.",
         "su_kien_chinh": [], "trang_thai_nhan_vat": [],
         "tinh_tiet": [{"noi_dung": "Lá thư bí mật của bà Nam",
                        "trang_thai": "da_gieo"}]},
        {"chuong": 2, "tom_tat": "Vàng tìm thấy lá thư và đọc được bí mật.",
         "su_kien_chinh": [], "trang_thai_nhan_vat": [],
         "tinh_tiet": [
             {"noi_dung": "Bí mật trong lá thư đã được tiết lộ",
              "trang_thai": "da_giai_quyet"},
             {"noi_dung": "Vàng mất dấu cáo ở bờ sông",
              "trang_thai": "da_gieo"}]},
    ]
    context = memory_mod.build_previous_context(summaries)
    check("tình tiết đã giải quyết (dù khác chữ) không bị báo mở",
          "Lá thư bí mật của bà Nam" not in context, f"({context!r})")
    check("tình tiết mở trong tóm tắt mới nhất vẫn còn",
          "Vàng mất dấu cáo ở bờ sông" in context)
    # Tình tiết mở ở chương cũ nhưng tóm tắt mới nhất không nhắc tới
    # (không được gộp tiếp) thì không còn trong context.
    summaries2 = [
        {"chuong": 1, "tom_tat": "x", "su_kien_chinh": [],
         "trang_thai_nhan_vat": [],
         "tinh_tiet": [{"noi_dung": "Chiếc chuông bạc bí ẩn",
                        "trang_thai": "da_gieo"}]},
        {"chuong": 2, "tom_tat": "y", "su_kien_chinh": [],
         "trang_thai_nhan_vat": [],
         "tinh_tiet": [{"noi_dung": "Vàng mất dấu cáo ở bờ sông",
                        "trang_thai": "da_gieo"}]},
    ]
    context2 = memory_mod.build_previous_context(summaries2)
    check("tình tiết mở cũ không được gộp vào tóm tắt mới thì không hiện",
          "Chiếc chuông bạc bí ẩn" not in context2, f"({context2!r})")
    check("tóm tắt các chương trước vẫn hiện (chỉ đổi phần tình tiết mở)",
          "Chương 1: x" in context2 and "Chương 2: y" in context2)
    # Tình tiết mở trùng nhau trong tóm tắt mới nhất chỉ liệt kê một lần.
    summaries3 = [
        {"chuong": 1, "tom_tat": "x", "su_kien_chinh": [],
         "trang_thai_nhan_vat": [],
         "tinh_tiet": [{"noi_dung": "Vàng mất dấu cáo ở bờ sông",
                        "trang_thai": "da_gieo"}]},
        {"chuong": 2, "tom_tat": "y", "su_kien_chinh": [],
         "trang_thai_nhan_vat": [],
         "tinh_tiet": [{"noi_dung": "Vàng mất dấu cáo ở bờ sông",
                        "trang_thai": "da_gieo"},
                       {"noi_dung": "Vàng mất dấu cáo ở bờ sông",
                        "trang_thai": "da_gieo"}]},
    ]
    context3 = memory_mod.build_previous_context(summaries3)
    check("tình tiết mở trùng nhau trong tóm tắt mới chỉ liệt kê một lần",
          context3.count("Vàng mất dấu cáo ở bờ sông") == 1,
          f"({context3!r})")


async def main() -> None:
    await test_item2_no_repair_when_truncated()
    test_item2_no_summary_when_truncated()
    test_item3_max_tokens_config()
    await test_item3_clients_use_configured_max()
    await test_item4_shared_pacing_and_retry_after()
    test_item5_apply_edit_force()
    test_item6_dotenv_loaded()
    test_item7_open_threads_from_latest_summary()
    print("\nTất cả test v0.2.3 đều đạt.")


if __name__ == "__main__":
    asyncio.run(main())
