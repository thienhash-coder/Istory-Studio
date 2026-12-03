"""Test đợt v0.3.0 — 7 mục (tách CODE/PROMPT) theo yêu cầu của Thiên.

Chạy offline với client giả (không gọi API thật). Mỗi mục có test tái
hiện trước (FAIL khi chưa sửa, PASS sau khi sửa).
Chạy:
    python tests/test_v030.py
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
FAKE_BIBLE = {
    "nhan_vat": [
        {"ten": "Gô", "vai_tro": "nhân vật chính",
         "tinh_cach": "Kiêu ngạo nhưng tốt bụng",
         "muc_tieu": "Được cả làng công nhận",
         "cach_noi": "Nói to, dùng từ khoe khoang", "ghi_chu": "Gà trống đỏ"},
        {"ten": "Vàng", "vai_tro": "nhân vật chính",
         "tinh_cach": "Lười biếng nhưng trung thành",
         "muc_tieu": "Được ngủ yên",
         "cach_noi": "Nói ngắn, ngáp dài", "ghi_chu": "Chó vàng hay ngủ gật"},
    ],
    "boi_canh": "Làng quê Việt Nam, sân nhà bà Tư",
    "quy_tac_the_gioi": ["Cáo chỉ ra ngoài vào ban đêm"],
    "phong_cach_ke": "Hài hước, ấm áp",
}
OLD_SUMMARY = {
    "chuong": 1,
    "tom_tat": "Tóm tắt CŨ: Gô gáy đánh thức cả làng.",
    "su_kien_chinh": ["Gô gáy lúc rạng sáng"],
    "trang_thai_nhan_vat": [{"ten": "Gô", "trang_thai": "Đang giận Vàng"}],
    "tinh_tiet": [
        {"noi_dung": "Bóng cáo lướt qua hàng rào", "trang_thai": "da_gieo"}],
}
NEW_SUMMARY = {
    "chuong": 1,
    "tom_tat": "Tóm tắt MỚI sau khi sửa tay: Gô không gáy nữa mà lặng lẽ đi tìm Vàng.",
    "su_kien_chinh": ["Gô lặng lẽ đi tìm Vàng"],
    "trang_thai_nhan_vat": [{"ten": "Gô", "trang_thai": "Đang lo cho Vàng"}],
    "tinh_tiet": [
        {"noi_dung": "Bóng cáo lướt qua hàng rào", "trang_thai": "da_gieo"}],
}
FAKE_CROSSCHECK = {
    "mau_thuan": [
        {"chi_tiet_outline": "Chương 2: Vàng bơi qua sông cứu Gô",
         "chi_tiet_bible": "Vàng sợ nước, không dám xuống sông",
         "mo_ta": "Outline cho Vàng bơi qua sông nhưng bible nói Vàng sợ nước."},
    ],
}


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'OK' if cond else 'FAIL'}] {name} {detail}")
    assert cond, f"{name} {detail}"


class RefreshMemoryClient:
    """Client giả cho mục 1: tóm tắt luôn trả bản MỚI."""

    provider = "fake"
    model = "fake-model"

    async def generate(self, system, user, expect_json=False,
                       temperature=0.7):
        return LLMResult(
            text=json.dumps(NEW_SUMMARY, ensure_ascii=False),
            prompt_tokens=10, completion_tokens=10, model=self.model)

    async def generate_stream(self, system, user, temperature=0.7):
        yield {"usage": {"prompt_tokens": 5, "completion_tokens": 5}}


def make_project_with_chapter(content: str, summary: dict | None = None,
                              number: int = 1) -> int:
    """Tạo truyện + một chương đã viết (bản mới nhất), kèm tóm tắt cũ."""
    db.init_db(config.DB_PATH)
    project_id = db.create_project(
        config.DB_PATH, "Gô và Vàng", "Gà trống bị cáo bắt",
        "thiếu nhi", "hài hước", "ngan", 200, 3, "fake")
    db.update_project_json(config.DB_PATH, project_id, "premise_json",
                           FAKE_PREMISE)
    db.update_project_json(config.DB_PATH, project_id, "outline_json",
                           FAKE_OUTLINE)
    db.save_chapter(config.DB_PATH, project_id, number, "Chương 1", "{}",
                    content, len(content.split()))
    if summary is not None:
        db.save_chapter_summary(config.DB_PATH, project_id, number,
                                summary)
    return project_id


def test_item1_refresh_memory_endpoint() -> None:
    """Mục 1: POST refresh-memory chạy lại tóm tắt cho phiên bản mới
    nhất và ghi đè summary_json — dùng sau khi sửa tay/áp dụng bản
    sửa, khi tóm tắt cũ không còn khớp nội dung chương."""
    from fastapi.testclient import TestClient  # noqa: E402
    from app import main as main_mod  # noqa: E402

    content_moi = " ".join(["nội-dung-mới"] * 60)
    project_id = make_project_with_chapter(content_moi, OLD_SUMMARY)
    real_get_client = main_mod.get_client
    main_mod.get_client = lambda provider: RefreshMemoryClient()
    try:
        with TestClient(main_mod.app) as client:
            res = client.post(
                f"/api/projects/{project_id}/chapters/1/refresh-memory")
            check("refresh-memory trả 200 + tóm tắt mới",
                  res.status_code == 200, f"({res.status_code} {res.text[:200]})")
            body = res.json()
            check("response là tóm tắt MỚI theo nội dung đã sửa",
                  body.get("tom_tat", "").startswith("Tóm tắt MỚI"),
                  f"({body.get('tom_tat')})")
        summaries = db.get_summaries(config.DB_PATH, project_id)
        check("summary_json trong DB đã đổi theo nội dung mới",
              len(summaries) == 1
              and summaries[0]["tom_tat"].startswith("Tóm tắt MỚI"),
              f"({summaries})")
    finally:
        main_mod.get_client = real_get_client


def test_item1_refresh_memory_chua_viet() -> None:
    """Mục 1: chương chưa viết thì refresh-memory báo lỗi rõ ràng."""
    from fastapi.testclient import TestClient  # noqa: E402
    from app import main as main_mod  # noqa: E402

    db.init_db(config.DB_PATH)
    project_id = db.create_project(
        config.DB_PATH, "Truyện trống", "Ý tưởng", "thiếu nhi",
        "hài hước", "ngan", 200, 3, "fake")
    with TestClient(main_mod.app) as client:
        res = client.post(
            f"/api/projects/{project_id}/chapters/1/refresh-memory")
        check("chương chưa viết thì refresh-memory báo 400",
              res.status_code == 400, f"({res.status_code})")
        check("thông báo lỗi nói rõ chương chưa được viết",
              "chưa được viết" in res.json().get("detail", ""),
              f"({res.json()})")


class CrosscheckClient:
    """Client giả cho mục 2: đối chiếu luôn trả một mâu thuẫn."""

    provider = "fake"
    model = "fake-model"

    async def generate(self, system, user, expect_json=False,
                       temperature=0.7):
        return LLMResult(
            text=json.dumps(FAKE_CROSSCHECK, ensure_ascii=False),
            prompt_tokens=10, completion_tokens=10, model=self.model)

    async def generate_stream(self, system, user, temperature=0.7):
        yield {"usage": {"prompt_tokens": 5, "completion_tokens": 5}}


async def test_item2_crosscheck_pipeline() -> None:
    """Mục 2: run_crosscheck gọi AI so sánh outline với bible, trả về
    danh sách mâu thuẫn — mỗi mâu thuẫn gồm chi tiết outline trái với
    chi tiết bible, validate bằng Pydantic."""
    from app.models import CrossCheckReport, MauThuan  # noqa: E402
    from app.pipeline import crosscheck as crosscheck_mod  # noqa: E402
    from app.models import Bible, Outline, Premise  # noqa: E402

    db.init_db(config.DB_PATH)
    project_id = db.create_project(
        config.DB_PATH, "Gô và Vàng", "Gà trống bị cáo bắt",
        "thiếu nhi", "hài hước", "ngan", 200, 3, "fake")
    premise = Premise.model_validate(FAKE_PREMISE)
    outline = Outline.model_validate(FAKE_OUTLINE)
    bible = Bible.model_validate(FAKE_BIBLE)
    report = await crosscheck_mod.run_crosscheck(
        CrosscheckClient(), config.DB_PATH, project_id, premise, outline,
        bible)
    check("crosscheck trả về CrossCheckReport",
          isinstance(report, CrossCheckReport))
    check("crosscheck tìm được đúng 1 mâu thuẫn",
          len(report.mau_thuan) == 1, f"({report.mau_thuan})")
    mt = report.mau_thuan[0]
    check("mâu thuẫn có đủ 3 trường outline/bible/mô tả",
          isinstance(mt, MauThuan)
          and "bơi qua sông" in mt.chi_tiet_outline
          and "sợ nước" in mt.chi_tiet_bible
          and "sợ nước" in mt.mo_ta,
          f"({mt})")


def test_item2_crosscheck_endpoint() -> None:
    """Mục 2: POST /crosscheck trả danh sách mâu thuẫn; thiếu bible
    thì báo lỗi rõ ràng."""
    from fastapi.testclient import TestClient  # noqa: E402
    from app import main as main_mod  # noqa: E402

    project_id = make_project_with_chapter(" ".join(["chữ"] * 60), None)
    db.update_project_json(config.DB_PATH, project_id, "bible_json",
                           FAKE_BIBLE)
    real_get_client = main_mod.get_client
    main_mod.get_client = lambda provider: CrosscheckClient()
    try:
        with TestClient(main_mod.app) as client:
            res = client.post(f"/api/projects/{project_id}/crosscheck")
            check("crosscheck trả 200 + danh sách mâu thuẫn",
                  res.status_code == 200, f"({res.status_code} {res.text[:200]})")
            body = res.json()
            check("endpoint trả đúng mâu thuẫn Vàng bơi qua sông",
                  len(body.get("mau_thuan", [])) == 1
                  and "bơi qua sông"
                  in body["mau_thuan"][0]["chi_tiet_outline"],
                  f"({body})")
    finally:
        main_mod.get_client = real_get_client

    # Thiếu bible thì báo 400 rõ ràng.
    project_id2 = make_project_with_chapter(" ".join(["chữ"] * 60), None)
    with TestClient(main_mod.app) as client:
        res = client.post(f"/api/projects/{project_id2}/crosscheck")
        check("chưa có bible thì crosscheck báo 400",
              res.status_code == 400, f"({res.status_code})")
        check("thông báo lỗi nói rõ chưa tạo bible",
              "bible" in res.json().get("detail", "").lower(),
              f"({res.json()})")


NEW_FIELDS_SUMMARY = {
    "chuong": 1,
    "tom_tat": "Gô gáy đánh thức cả làng.",
    "su_kien_chinh": ["Gô gáy lúc rạng sáng"],
    "trang_thai_nhan_vat": [{"ten": "Gô", "trang_thai": "Đang giận Vàng"}],
    "tinh_tiet": [
        {"noi_dung": "Bóng cáo lướt qua hàng rào", "trang_thai": "da_gieo"}],
    "trang_thai_cuoi_chuong":
        "Gô: ở chuồng, cánh phải bị thương, mặc áo rách; Vàng: ở sân, "
        "còn sống, mang theo đèn dầu. Cáo chưa bị bắt.",
    "mau_thuan_phat_hien": [
        "Chương này nói Vàng sợ nước nhưng chương trước Vàng bơi qua sông"],
}


def test_item3_summary_new_fields() -> None:
    """Mục 3: ChapterSummary có thêm trang_thai_cuoi_chuong (vị trí,
    thương tích, trang phục/trang bị, ai bị bắt/chết/còn sống) và
    mau_thuan_phat_hien (chi tiết trái với chương trước) — tóm tắt cũ
    thiếu hai trường này vẫn load được nhờ giá trị mặc định."""
    from app.models import ChapterSummary  # noqa: E402
    from app.pipeline import memory as memory_mod  # noqa: E402

    summary = ChapterSummary.model_validate(NEW_FIELDS_SUMMARY)
    check("tóm tắt có hai trường mới validate được",
          "cánh phải bị thương" in summary.trang_thai_cuoi_chuong
          and len(summary.mau_thuan_phat_hien) == 1,
          f"({summary.trang_thai_cuoi_chuong})")
    # Lưu/đọc lại từ DB giữ nguyên hai trường mới.
    project_id = make_project_with_chapter(" ".join(["chữ"] * 60), None)
    db.save_chapter_summary(config.DB_PATH, project_id, 1,
                            summary.model_dump())
    summaries = db.get_summaries(config.DB_PATH, project_id)
    check("tóm tắt lưu/đọc lại từ DB giữ hai trường mới",
          len(summaries) == 1
          and "cánh phải bị thương"
          in summaries[0].get("trang_thai_cuoi_chuong", "")
          and summaries[0].get("mau_thuan_phat_hien") == [
              "Chương này nói Vàng sợ nước nhưng chương trước Vàng bơi qua sông"],
          f"({summaries})")
    # Tóm tắt cũ (chưa có hai trường) vẫn load được nhờ giá trị mặc định.
    old = ChapterSummary.model_validate(OLD_SUMMARY)
    check("tóm tắt cũ thiếu hai trường vẫn validate (mặc định rỗng)",
          old.trang_thai_cuoi_chuong == "" and old.mau_thuan_phat_hien == [],
          f"({old.trang_thai_cuoi_chuong!r}, {old.mau_thuan_phat_hien})")
    # Prompt viết chương sau chứa trạng thái cuối chương của chương trước.
    context = memory_mod.build_previous_context([dict(NEW_FIELDS_SUMMARY)])
    check("context chương sau chứa trạng thái cuối chương trước",
          "cánh phải bị thương" in context
          and "mang theo đèn dầu" in context,
          f"({context})")


def test_item3_memory_prompt_asks_new_fields() -> None:
    """Mục 3: prompt tóm tắt (memory.txt) yêu cầu AI điền hai trường
    mới khi tóm tắt chương."""
    from app.pipeline.prompts import load_prompt, render  # noqa: E402

    rendered = render(
        load_prompt("memory"),
        tom_tat_truoc_json="[]",
        so_chuong="1",
        noi_dung_chuong="nội dung chương 1")
    check("prompt tóm tắt yêu cầu điền trang_thai_cuoi_chuong",
          "trang_thai_cuoi_chuong" in rendered)
    check("prompt tóm tắt yêu cầu điền mau_thuan_phat_hien",
          "mau_thuan_phat_hien" in rendered)


def test_item4_memory_rules_threads_only() -> None:
    """Mục 4: memory.txt quy định tinh_tiet CHỈ gồm tình tiết cốt
    truyện (mối đe dọa, bí mật, lời hứa) — KHÔNG ghi thương tích, vật
    mang theo hay tình huống đang diễn ra (những thứ đó thuộc về
    trang_thai_cuoi_chuong); trích dẫn phải nguyên văn, không
    paraphrase."""
    from app.pipeline.prompts import load_prompt, render  # noqa: E402

    rendered = render(
        load_prompt("memory"),
        tom_tat_truoc_json="[]",
        so_chuong="1",
        noi_dung_chuong="nội dung chương 1")
    check("tinh_tiet chỉ gồm tình tiết cốt truyện",
          "chỉ gồm tình tiết cốt truyện" in rendered)
    for kind in ("mối đe dọa", "bí mật", "lời hứa"):
        check(f"tinh_tiet gồm '{kind}'",
              kind in rendered)
    check("tinh_tiet KHÔNG ghi thương tích",
          "KHÔNG ghi" in rendered and "thương tích" in rendered)
    check("vật mang theo và tình huống đang diễn ra thuộc về "
          "trang_thai_cuoi_chuong",
          "vật mang theo" in rendered
          and "tình huống đang diễn ra" in rendered
          and 'thuộc về "trang_thai_cuoi_chuong"' in rendered)
    check("trích dẫn phải nguyên văn từ chương",
          "nguyên văn" in rendered)
    check("trích dẫn không được paraphrase",
          "không paraphrase" in rendered)


def test_item5_draft_priority_rules() -> None:
    """Mục 5: draft_chapter.txt thêm quy tắc ưu tiên khi xung đột
    (chương trước > bible > outline), bảo vệ nhân vật còn vai ở
    chương sau, không dùng câu cửa miệng mâu thuẫn hoàn cảnh, mỗi
    chương ít nhất một mốc thời gian theo bible."""
    from app.pipeline.prompts import load_prompt, render  # noqa: E402

    rendered = render(
        load_prompt("draft_chapter"),
        premise_json="{}",
        chuong_json="{}",
        beats_json="{}",
        so_tu_muc_tieu="2000",
        bible_json="{}",
        tom_tat_truoc="(chương đầu tiên)",
        outline_cac_chuong_sau="[]")
    check("có thứ tự ưu tiên khi xung đột",
          "thứ tự ưu tiên" in rendered.lower())
    check("ưu tiên 1 là sự kiện đã xảy ra ở chương trước",
          "(1) sự kiện đã xảy ra ở chương trước" in rendered)
    check("ưu tiên 2 là bible, ưu tiên 3 là outline",
          "(2) bible" in rendered and "(3) outline" in rendered)
    check("outline trái thì điều chỉnh nhẹ thay vì làm theo outline",
          "điều chỉnh nhẹ cho nhất quán thay vì làm theo outline"
          in rendered)
    check("nhân vật còn vai ở chương sau không được bị bắt/chết/"
          "biến mất trừ khi outline nói",
          "không được bị bắt" in rendered
          and "trừ khi outline nói" in rendered)
    check("không dùng câu cửa miệng mẫu nếu mâu thuẫn với hoàn cảnh",
          "câu cửa miệng" in rendered
          and "mâu thuẫn với hoàn cảnh" in rendered)
    check("mỗi chương ít nhất một mốc thời gian theo bible",
          "ít nhất một mốc thời gian" in rendered
          and "theo bible" in rendered)


def test_item6_edit_extra_checks() -> None:
    """Mục 6: edit.txt thêm mục kiểm tra nhất quán với outline và
    bible (trang bị, địa hình, mức nước, quy ước hội thoại, mốc thời
    gian, nhân vật xuất hiện đúng chương) và lỗi nội tại (tư thế cơ
    thể, khoảng cách nghe/thấy)."""
    from app.pipeline.prompts import load_prompt, render  # noqa: E402

    rendered = render(
        load_prompt("edit"),
        premise_json="{}",
        bible_json="{}",
        tom_tat_truoc="(chương đầu tiên)",
        chuong_json="{}",
        noi_dung_chuong="nội dung chương",
        outline_cac_chuong_sau="[]")
    check("có mục kiểm tra nhất quán với outline và bible",
          "nhất quán với outline và bible" in rendered.lower())
    for item in ("trang bị", "địa hình", "mức nước",
                 "quy ước hội thoại", "mốc thời gian",
                 "nhân vật xuất hiện đúng chương"):
        check(f"kiểm tra nhất quán gồm '{item}'",
              item in rendered)
    check("có mục kiểm tra lỗi nội tại",
          "lỗi nội tại" in rendered.lower())
    check("lỗi nội tại gồm tư thế cơ thể",
          "tư thế cơ thể" in rendered)
    check("lỗi nội tại gồm khoảng cách nghe/thấy",
          "khoảng cách nghe/thấy" in rendered)


NEW_FIELDS_BIBLE = dict(FAKE_BIBLE, **{
    "quy_uoc_hoi_thoai":
        "Người làng xưng 'tôi - ông/bà'; Gô xưng 'ta' với Vàng; "
        "không ai được gọi Cáo là 'bạn'.",
    "bo_cuc_khong_gian":
        "Nhà bà Tư tới bờ sông mất nửa giờ đi bộ; hang cáo cách làng "
        "một ngày đường qua rừng tre.",
    "cach_goi_cac_phe":
        "Phe làng gọi là 'dân làng'; phe cáo gọi là 'bầy cáo'; "
        "không gọi cáo là 'thú rừng' chung chung.",
})


def test_item7_bible_new_fields() -> None:
    """Mục 7: Bible có thêm quy_uoc_hoi_thoai, bo_cuc_khong_gian,
    cach_goi_cac_phe — bible mới có ba trường này validate + lưu/đọc
    lại được; bible cũ thiếu ba trường vẫn load được nhờ mặc định."""
    from app.models import Bible  # noqa: E402

    bible = Bible.model_validate(NEW_FIELDS_BIBLE)
    check("bible có ba trường quy ước mới",
          "xưng 'ta'" in bible.quy_uoc_hoi_thoai
          and "nửa giờ đi bộ" in bible.bo_cuc_khong_gian
          and "bầy cáo" in bible.cach_goi_cac_phe,
          f"({bible.quy_uoc_hoi_thoai})")
    project_id = make_project_with_chapter(" ".join(["chữ"] * 60), None)
    db.update_project_json(config.DB_PATH, project_id, "bible_json",
                           bible.model_dump())
    saved = db.get_project(config.DB_PATH, project_id)
    check("bible lưu/đọc lại từ DB giữ ba trường mới",
          "bầy cáo" in (saved["bible_json"] or ""),
          f"({saved['bible_json'][:200]})")
    old = Bible.model_validate(FAKE_BIBLE)
    check("bible cũ thiếu ba trường vẫn validate (mặc định rỗng)",
          old.quy_uoc_hoi_thoai == ""
          and old.bo_cuc_khong_gian == ""
          and old.cach_goi_cac_phe == "")


def test_item7_bible_outline_prompts_ask_conventions() -> None:
    """Mục 7: prompt bible yêu cầu AI tạo ba trường quy ước mới;
    prompt outline yêu cầu dùng cách xưng hô, khoảng cách di chuyển
    và cách gọi các phe nhất quán (các quy ước này sẽ được chốt trong
    bible vì outline tạo trước bible)."""
    from app.pipeline.prompts import load_prompt, render  # noqa: E402

    bible_rendered = render(
        load_prompt("bible"),
        premise_json="{}",
        outline_json="{}",
        the_loai="thiếu nhi")
    for field in ("quy_uoc_hoi_thoai", "bo_cuc_khong_gian",
                  "cach_goi_cac_phe"):
        check(f"prompt bible yêu cầu tạo trường {field}",
              field in bible_rendered)
    outline_rendered = render(
        load_prompt("outline"),
        premise_json="{}",
        the_loai="thiếu nhi",
        tong_so_chuong="3",
        so_tu_moi_chuong="2000")
    check("prompt outline yêu cầu cách xưng hô nhất quán",
          "cách xưng hô" in outline_rendered.lower())
    check("prompt outline yêu cầu khoảng cách di chuyển nhất quán",
          "khoảng cách di chuyển" in outline_rendered.lower())
    check("prompt outline yêu cầu cách gọi các phe nhất quán",
          "cách gọi các phe" in outline_rendered.lower())


def main() -> None:
    test_item1_refresh_memory_endpoint()
    test_item1_refresh_memory_chua_viet()
    asyncio.run(test_item2_crosscheck_pipeline())
    test_item2_crosscheck_endpoint()
    test_item3_summary_new_fields()
    test_item3_memory_prompt_asks_new_fields()
    test_item4_memory_rules_threads_only()
    test_item5_draft_priority_rules()
    test_item6_edit_extra_checks()
    test_item7_bible_new_fields()
    test_item7_bible_outline_prompts_ask_conventions()
    print("\nTất cả test v0.3.0 đều đạt.")


if __name__ == "__main__":
    main()
