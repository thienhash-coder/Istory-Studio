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


async def main() -> None:
    await test_item2_no_repair_when_truncated()
    test_item2_no_summary_when_truncated()
    print("\nTất cả test v0.2.3 đều đạt.")


if __name__ == "__main__":
    asyncio.run(main())
