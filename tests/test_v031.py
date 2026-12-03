"""Test đợt v0.3.1 — 6 mục theo review của Claude trên v0.3.0.

Chạy offline với client giả (không gọi API thật). Mỗi mục có test tái
hiện trước (FAIL khi chưa sửa, PASS sau khi sửa).
Chạy:
    python tests/test_v031.py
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

FAKE_PREMISE = {
    "logline": "Gà trống Gô bị cáo bắt đi lúc nửa đêm.",
    "chu_de": "Tình bạn và lòng dũng cảm",
    "giong_van": "hài hước, ấm áp",
    "ngoi_ke": "ngôi thứ ba",
    "tom_tat": "Gô kiêu ngạo, Vàng lười biếng. Cáo bắt Gô đi.",
}
FAKE_OUTLINE = {
    "tong_so_chuong": 3,
    "chapters": [
        {"so_chuong": 1, "tieu_de": "Tiếng gáy lúc rạng sáng",
         "muc_tieu": "Giới thiệu Gô và Vàng",
         "xung_dot": "Gô chê Vàng lười, Vàng giận",
         "dien_bien": ["Gô gáy đánh thức cả làng", "Vàng ngủ gật khi trực",
                       "Hai bạn cãi nhau"],
         "ket_chuong": "Đêm xuống, bóng cáo lướt qua hàng rào."},
        {"so_chuong": 2, "tieu_de": "Nửa đêm",
         "muc_tieu": "Cáo bắt Gô", "xung_dot": "Vàng ngủ say, cáo lẻn vào",
         "dien_bien": ["Cáo rình từ bụi tre", "Gô bị tha đi",
                       "Vàng tỉnh dậy thấy chuồng trống"],
         "ket_chuong": "Vàng ngửi thấy mùi cáo còn vương trên cỏ."},
        {"so_chuong": 3, "tieu_de": "Đoàn tụ",
         "muc_tieu": "Cứu Gô về", "xung_dot": "Đối mặt cáo trong hang",
         "dien_bien": ["Vàng lần theo dấu vết", "Gô gáy làm cáo giật mình",
                       "Cả hai chạy về làng"],
         "ket_chuong": "Bình minh lên, Gô gáy, Vàng sủa vang."},
    ],
}
FAKE_BEATS = {
    "chuong": 1, "tieu_de_chuong": "Tiếng gáy lúc rạng sáng",
    "canh": [
        {"so_canh": i, "tieu_de": f"Cảnh {i}", "muc_tieu": f"Mục tiêu {i}",
         "dien_bien": f"Diễn biến cảnh {i}.", "nhan_vat": ["Gô", "Vàng"]}
        for i in range(1, 6)
    ],
}
FAKE_BEATS_CH2 = {
    "chuong": 2, "tieu_de_chuong": "Nửa đêm",
    "canh": [
        {"so_canh": i, "tieu_de": f"Cảnh {i}", "muc_tieu": f"Mục tiêu {i}",
         "dien_bien": f"Diễn biến cảnh {i}.", "nhan_vat": ["Cáo", "Gô"]}
        for i in range(1, 6)
    ],
}
FAKE_EDIT = {
    "van_de": [
        {"loai": "lap_tu", "mo_ta": "Cụm 'bỗng nhiên' lặp 3 lần",
         "vi_tri": "Đoạn Vàng tỉnh dậy"}],
    "ban_sua": " ".join(["chữ"] * 55),
    "tom_tat_sua": "Bỏ 2 lần 'bỗng nhiên'.",
}
FAKE_SUMMARY_CONTRA = {
    "chuong": 1,
    "tom_tat": "Gô gáy đánh thức cả làng, Vàng bơi qua sông cứu Gô.",
    "su_kien_chinh": ["Gô gáy lúc rạng sáng", "Vàng bơi qua sông"],
    "trang_thai_nhan_vat": [{"ten": "Gô", "trang_thai": "Đang ở chuồng"}],
    "tinh_tiet": [
        {"noi_dung": "Bóng cáo lướt qua hàng rào", "trang_thai": "da_gieo"}],
    "trang_thai_cuoi_chuong": "Gô ở chuồng; Vàng ở bờ sông, còn sống.",
    "mau_thuan_phat_hien": [
        "Chương này nói Vàng sợ nước nhưng chương trước Vàng bơi qua sông"],
}


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'OK' if cond else 'FAIL'}] {name} {detail}")
    assert cond, f"{name} {detail}"


def make_project() -> int:
    """Tạo truyện đã có premise + outline (target 60 từ/chương)."""
    db.init_db(config.DB_PATH)
    project_id = db.create_project(
        config.DB_PATH, "Gô và Vàng", "Gà trống bị cáo bắt",
        "thiếu nhi", "hài hước", "ngan", 60, 3, "fake")
    db.update_project_json(config.DB_PATH, project_id, "premise_json",
                           FAKE_PREMISE)
    db.update_project_json(config.DB_PATH, project_id, "outline_json",
                           FAKE_OUTLINE)
    return project_id


class SummaryContraClient:
    """Client giả: stream viết 60 từ, tóm tắt trả bản có mâu thuẫn."""

    provider = "fake"
    model = "fake-model"

    async def generate(self, system, user, expect_json=False,
                       temperature=0.7):
        return LLMResult(
            text=json.dumps(FAKE_SUMMARY_CONTRA, ensure_ascii=False),
            prompt_tokens=10, completion_tokens=10, model=self.model)

    async def generate_stream(self, system, user, temperature=0.7):
        text = " ".join(["chữ"] * 60)
        for i in range(0, len(text), 10):
            yield {"delta": text[i:i + 10]}
        yield {"usage": {"prompt_tokens": 50, "completion_tokens": 30}}


def test_item2_draft_memory_event_has_contradictions() -> None:
    """Mục 2: sự kiện SSE memory khi viết xong chương phải trả kèm
    mau_thuan_phat_hien để giao diện hiện cảnh báo vàng — kiểm tra
    đầu cuối qua endpoint draft (client giả)."""
    from fastapi.testclient import TestClient  # noqa: E402
    from app import main as main_mod  # noqa: E402

    project_id = make_project()
    real_get_client = main_mod.get_client
    main_mod.get_client = lambda provider: SummaryContraClient()
    try:
        with TestClient(main_mod.app) as client:
            with client.stream(
                    "POST",
                    f"/api/projects/{project_id}/chapters/1/draft",
                    json={"beats": FAKE_BEATS}) as res:
                check("draft SSE trả 200",
                      res.status_code == 200,
                      f"({res.status_code})")
                body = res.read().decode("utf-8")
    finally:
        main_mod.get_client = real_get_client
    events = [json.loads(line[6:])
              for line in body.splitlines()
              if line.startswith("data: ")]
    memory_events = [e["memory"] for e in events if "memory" in e]
    check("luồng SSE có đúng 1 sự kiện memory sau khi viết xong",
          len(memory_events) == 1, f"({len(memory_events)})")
    check("sự kiện memory kèm mau_thuan_phat_hien",
          memory_events[0].get("mau_thuan_phat_hien") == [
              "Chương này nói Vàng sợ nước nhưng chương trước "
              "Vàng bơi qua sông"],
          f"({memory_events[0].get('mau_thuan_phat_hien')})")
    summaries = db.get_summaries(config.DB_PATH, project_id)
    check("tóm tắt lưu vào DB giữ mau_thuan_phat_hien",
          len(summaries) == 1
          and summaries[0].get("mau_thuan_phat_hien") == [
              "Chương này nói Vàng sợ nước nhưng chương trước "
              "Vàng bơi qua sông"],
          f"({summaries})")


def test_item3_only_latest_end_state() -> None:
    """Mục 3: build_previous_context chỉ in trạng thái cuối chương của
    chương GẦN NHẤT, nhãn "TRẠNG THÁI HIỆN TẠI (cuối chương N)" — in
    của mọi chương thì model dễ lẫn trạng thái cũ và hiện tại."""
    from app.pipeline import memory as memory_mod  # noqa: E402

    summaries = [
        {"chuong": 1, "tom_tat": "Chương 1.", "su_kien_chinh": [],
         "trang_thai_nhan_vat": [], "tinh_tiet": [],
         "trang_thai_cuoi_chuong": "Gô ở chuồng, cánh phải bị thương."},
        {"chuong": 2, "tom_tat": "Chương 2.", "su_kien_chinh": [],
         "trang_thai_nhan_vat": [], "tinh_tiet": [],
         "trang_thai_cuoi_chuong":
             "Gô ở hang cáo, cánh đã lành, mặc áo mới."},
        {"chuong": 3, "tom_tat": "Chương 3.", "su_kien_chinh": [],
         "trang_thai_nhan_vat": [], "tinh_tiet": [],
         "trang_thai_cuoi_chuong":
             "Gô ở sân, còn sống, mang theo đèn dầu."},
    ]
    context = memory_mod.build_previous_context(summaries)
    check("trạng thái cuối chương 1 không xuất hiện trong context",
          "cánh phải bị thương" not in context, f"({context})")
    check("trạng thái cuối chương 2 không xuất hiện trong context",
          "cánh đã lành" not in context, f"({context})")
    check("trạng thái cuối chương gần nhất (3) có trong context",
          "mang theo đèn dầu" in context, f"({context})")
    check("nhãn trạng thái hiện tại đúng dạng",
          "TRẠNG THÁI HIỆN TẠI (cuối chương 3)" in context,
          f"({context})")
    check("không còn nhãn cũ 'Trạng thái cuối chương:'",
          "Trạng thái cuối chương:" not in context, f"({context})")
    # Tóm tắt, sự kiện, tình tiết của các chương trước vẫn đầy đủ.
    check("tóm tắt các chương trước vẫn đầy đủ",
          "Chương 1." in context and "Chương 2." in context
          and "Chương 3." in context, f"({context})")
    # Một chương duy nhất: trạng thái của nó là trạng thái hiện tại.
    single = memory_mod.build_previous_context([summaries[0]])
    check("một chương duy nhất thì trạng thái của nó là hiện tại",
          "TRẠNG THÁI HIỆN TẠI (cuối chương 1)" in single
          and "cánh phải bị thương" in single, f"({single})")


class DraftCaptureClient:
    """Client giả ghi lại prompt viết chương (stream) và trả tóm tắt
    hợp lệ khi được gọi generate (để bước tóm tắt sau khi viết xong
    không lỗi)."""

    provider = "fake"
    model = "fake-model"

    def __init__(self):
        self.last_stream_user = ""

    async def generate(self, system, user, expect_json=False,
                       temperature=0.7):
        return LLMResult(
            text=json.dumps(FAKE_SUMMARY_CONTRA, ensure_ascii=False),
            prompt_tokens=10, completion_tokens=10, model=self.model)

    async def generate_stream(self, system, user, temperature=0.7):
        self.last_stream_user = user
        text = " ".join(["chữ"] * 60)
        for i in range(0, len(text), 10):
            yield {"delta": text[i:i + 10]}
        yield {"usage": {"prompt_tokens": 50, "completion_tokens": 30}}


class EditCaptureClient:
    """Client giả ghi lại prompt biên tập rồi trả báo cáo sửa mẫu."""

    provider = "fake"
    model = "fake-model"

    def __init__(self):
        self.last_user = ""

    async def generate(self, system, user, expect_json=False,
                       temperature=0.7):
        self.last_user = user
        return LLMResult(
            text=json.dumps(FAKE_EDIT, ensure_ascii=False),
            prompt_tokens=10, completion_tokens=10, model=self.model)

    async def generate_stream(self, system, user, temperature=0.7):
        yield {"usage": {"prompt_tokens": 5, "completion_tokens": 5}}


async def test_item4_draft_receives_later_chapters() -> None:
    """Mục 4: prompt viết chương 2 chứa outline chương 3 (chương SAU)
    để bảo vệ nhân vật còn vai ở chương sau, và không chứa outline
    chương 1 (chương trước đó)."""
    from app.models import BeatSheet, Outline, Premise  # noqa: E402
    from app.pipeline import draft as draft_mod  # noqa: E402

    premise = Premise.model_validate(FAKE_PREMISE)
    outline = Outline.model_validate(FAKE_OUTLINE)
    ch2, ch3 = outline.chapters[1], outline.chapters[2]
    beats2 = BeatSheet.model_validate(FAKE_BEATS_CH2)
    client = DraftCaptureClient()
    events = []
    async for event in draft_mod.draft_chapter_stream(
            client, None, 1, premise, ch2, beats2, target_words=60,
            outline_later=[ch3]):
        events.append(event)
    check("draft chương 2 chạy xong có sự kiện done",
          any("done" in e for e in events))
    check("prompt viết chương 2 chứa outline chương sau (Đoàn tụ)",
          "Đoàn tụ" in client.last_stream_user,
          f"({client.last_stream_user[:300]})")
    check("prompt viết chương 2 không chứa outline chương 1",
          "Tiếng gáy lúc rạng sáng" not in client.last_stream_user)
    check("quy tắc bảo vệ nhân vật dùng danh sách chương sau",
          "Outline các chương SAU" in client.last_stream_user)


async def test_item4_edit_receives_later_chapters() -> None:
    """Mục 4: prompt biên tập chương 2 chứa outline chương 3 (để kiểm
    tra nhân vật còn vai ở chương sau có bị viết chết/mất không) và
    không chứa outline chương 1."""
    from app.models import Outline, Premise  # noqa: E402
    from app.pipeline import edit as edit_mod  # noqa: E402

    premise = Premise.model_validate(FAKE_PREMISE)
    outline = Outline.model_validate(FAKE_OUTLINE)
    ch2, ch3 = outline.chapters[1], outline.chapters[2]
    client = EditCaptureClient()
    report = await edit_mod.run_edit(
        client, None, 1, None, "", ch2, "nội dung chương 2",
        premise=premise, outline_later=[ch3])
    check("edit trả báo cáo biên tập", report.ban_sua != "")
    check("prompt biên tập chương 2 chứa outline chương sau (Đoàn tụ)",
          "Đoàn tụ" in client.last_user)
    check("prompt biên tập chương 2 không chứa outline chương 1",
          "Tiếng gáy lúc rạng sáng" not in client.last_user)
    check("quy tắc bảo vệ nhân vật dùng danh sách chương sau",
          "Outline các chương SAU" in client.last_user)


def test_item4_draft_endpoint_passes_later_chapters() -> None:
    """Mục 4: endpoint draft chương 2 tự tính outline các chương sau
    từ outline toàn truyện và truyền vào prompt (không cần client
    truyền thêm)."""
    from fastapi.testclient import TestClient  # noqa: E402
    from app import main as main_mod  # noqa: E402

    project_id = make_project()
    client = DraftCaptureClient()
    real_get_client = main_mod.get_client
    main_mod.get_client = lambda provider: client
    try:
        with TestClient(main_mod.app) as tc:
            with tc.stream(
                    "POST",
                    f"/api/projects/{project_id}/chapters/2/draft",
                    json={"beats": FAKE_BEATS_CH2}) as res:
                check("draft chương 2 qua endpoint trả 200",
                      res.status_code == 200,
                      f"({res.status_code})")
                res.read()
    finally:
        main_mod.get_client = real_get_client
    check("endpoint chương 2 truyền outline chương 3 vào prompt",
          "Đoàn tụ" in client.last_stream_user)
    check("endpoint chương 2 không truyền outline chương 1",
          "Tiếng gáy lúc rạng sáng" not in client.last_stream_user)


def main() -> None:
    test_item2_draft_memory_event_has_contradictions()
    test_item3_only_latest_end_state()
    asyncio.run(test_item4_draft_receives_later_chapters())
    asyncio.run(test_item4_edit_receives_later_chapters())
    test_item4_draft_endpoint_passes_later_chapters()
    print("\nTất cả test v0.3.1 đều đạt.")


if __name__ == "__main__":
    main()
