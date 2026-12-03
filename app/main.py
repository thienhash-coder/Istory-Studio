"""Istory Studio — Giai đoạn 2 (FastAPI + giao diện HTML).

Chạy: python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
(hoặc bấm run.bat trên Windows). Mở http://127.0.0.1:8000

API key KHÔNG bao giờ xuất hiện trong response (xem config.public_settings).
"""
from __future__ import annotations

import io
import json
import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, db, exporter
from .llm.base import ApiError
from .llm.factory import get_client
from .models import BeatSheet, Bible, Outline, Premise
from .pipeline import beats as beats_mod
from .pipeline import bible as bible_mod
from .pipeline import crosscheck as crosscheck_mod
from .pipeline import draft as draft_mod
from .pipeline import edit as edit_mod
from .pipeline import memory as memory_mod
from .pipeline import outline as outline_mod
from .pipeline import premise as premise_mod

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, "static")

app = FastAPI(title="Istory Studio")


@app.on_event("startup")
def _startup() -> None:
    db.init_db()


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------
class CreateProjectRequest(BaseModel):
    title: str = ""
    idea: str
    genre: str = "ngôn tình"
    voice: str = ""
    length_kind: str = "ngan"  # ngan | dai
    target_words: int = 2000


class SaveSettingsRequest(BaseModel):
    provider: str = ""
    gemini_api_key: str = ""
    deepseek_api_key: str = ""
    gemini_model: str = ""
    deepseek_model: str = ""
    temperature: str = ""


class TestKeyRequest(BaseModel):
    provider: str


class DraftRequest(BaseModel):
    beats: dict = Field(default_factory=dict)


class ApplyEditRequest(BaseModel):
    content: str
    # Người dùng tự sửa tay trong ô chương rồi bấm áp dụng: cho lưu dù
    # bản sửa ngắn hơn một nửa bản gốc (xem apply_edit).
    force: bool = False


class VoiceRequest(BaseModel):
    voice: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _project_or_404(project_id: int) -> dict:
    project = db.get_project(None, project_id)
    if not project:
        raise HTTPException(404, "Không tìm thấy truyện này.")
    return project


def _load_premise(project: dict) -> Premise:
    raw = project.get("premise_json") or ""
    if not raw:
        raise HTTPException(400, "Chưa tạo premise — bấm 'Tạo premise' trước.")
    try:
        return Premise.model_validate_json(raw)
    except ValueError as exc:
        raise HTTPException(400, f"Premise đã lưu bị lỗi: {exc}") from exc


def _load_outline(project: dict) -> Outline:
    raw = project.get("outline_json") or ""
    if not raw:
        raise HTTPException(400, "Chưa tạo outline — bấm 'Tạo outline' trước.")
    try:
        return Outline.model_validate_json(raw)
    except ValueError as exc:
        raise HTTPException(400, f"Outline đã lưu bị lỗi: {exc}") from exc


def _load_bible(project: dict) -> Bible | None:
    raw = project.get("bible_json") or ""
    if not raw:
        return None
    try:
        return Bible.model_validate_json(raw)
    except ValueError:
        return None


def _outline_chapter(project: dict, number: int):
    outline = _load_outline(project)
    chapter = next((c for c in outline.chapters
                    if c.so_chuong == number), None)
    if chapter is None:
        raise HTTPException(400, f"Outline không có chương {number}.")
    return outline, chapter


def _latest_chapters(project_id: int) -> list[dict]:
    """Chương mới nhất mỗi số chương, theo thứ tự."""
    seen: dict[int, dict] = {}
    for row in db.list_chapters(None, project_id):
        seen.setdefault(row["number"], row)
    return [seen[n] for n in sorted(seen)]


def _friendly_error(exc: Exception) -> HTTPException:
    """Đổi lỗi kỹ thuật thành thông báo tiếng Việt, không lộ key."""
    if isinstance(exc, ApiError):
        if exc.status == 401:
            msg = "Key sai hoặc đã bị thu hồi — kiểm tra lại key trong mục Cài đặt."
        elif exc.status == 404:
            msg = "Model không tồn tại — kiểm tra lại ô Model trong mục Cài đặt."
        elif exc.status == 429:
            # base.py đã kèm thời gian chờ thật ("Hết lượt gọi API, thử
            # lại sau 24 giờ") khi server gửi Retry-After quá lớn — giữ
            # nguyên câu đó, đừng thay bằng câu cố định "ít phút" kẻo
            # người dùng hết quota ngày bị dẫn dắt sai (mục 2, v0.2.5).
            if "Hết lượt gọi API" in exc.message:
                msg = exc.message
            else:
                msg = "Hết lượt gọi / quá giới hạn — thử lại sau ít phút."
        elif exc.status == 0:
            msg = f"Lỗi mạng: {exc.message[:200]}"
        else:
            msg = f"Nhà cung cấp lỗi (HTTP {exc.status}). Thử lại sau."
        return HTTPException(502, msg)
    return HTTPException(500, str(exc)[:500])


# ---------------------------------------------------------------------------
# Cài đặt (ô nhập API key giống TMP Studio)
# ---------------------------------------------------------------------------
@app.get("/api/settings")
def get_settings() -> dict:
    return config.public_settings()


@app.post("/api/settings")
def save_settings(req: SaveSettingsRequest) -> dict:
    patch = {k: v for k, v in req.model_dump().items() if v != ""}
    if "provider" in patch and patch["provider"] not in config.PROVIDERS:
        raise HTTPException(400, "Provider không hợp lệ.")
    return config.save_settings(patch)


@app.post("/api/settings/test-key")
async def test_key(req: TestKeyRequest) -> dict:
    try:
        client = get_client(req.provider)
        result = await client.generate(
            "Bạn là trợ lý.", "Reply with: ok", expect_json=False)
    except Exception as exc:  # noqa: BLE001 - báo lỗi rõ cho UI
        raise _friendly_error(exc) from exc
    return {"ok": True,
            "message": f"Key dùng được (model {client.model} trả lời: "
                       f"{result.text.strip()[:50]})"}


# ---------------------------------------------------------------------------
# Dự án
# ---------------------------------------------------------------------------
@app.post("/api/projects")
def create_project(req: CreateProjectRequest) -> dict:
    if not req.idea.strip():
        raise HTTPException(400, "Nhập ý tưởng trước đã.")
    length_kind = req.length_kind if req.length_kind in ("ngan", "dai") \
        else "ngan"
    chapters_target = 3 if length_kind == "ngan" else 20
    target_words = max(500, min(5000, req.target_words or 2000))
    project_id = db.create_project(
        None, req.title.strip() or req.idea.strip()[:40], req.idea,
        req.genre, req.voice, length_kind, target_words, chapters_target,
        config.load_settings().get("provider", "gemini"))
    return _project_or_404(project_id)


@app.get("/api/projects")
def list_projects() -> list[dict]:
    projects = db.list_projects(None)
    for project in projects:
        project["total_cost_usd"] = db.total_cost(None, project["id"])
        project["chapters"] = _latest_chapters(project["id"])
    return projects


@app.get("/api/projects/{project_id}")
def get_project(project_id: int) -> dict:
    project = _project_or_404(project_id)
    project["total_cost_usd"] = db.total_cost(None, project_id)
    project["chapters"] = _latest_chapters(project_id)
    project["token_logs"] = db.get_token_logs(None, project_id)
    project["summaries"] = db.get_summaries(None, project_id)
    return project


@app.put("/api/projects/{project_id}/voice")
def change_voice(project_id: int, req: VoiceRequest) -> dict:
    """Đổi giọng văn: áp cho các chương viết mới/viết lại sau này.
    Chương đã viết giữ nguyên."""
    project = _project_or_404(project_id)
    voice = req.voice.strip()
    if not voice:
        raise HTTPException(400, "Nhập giọng văn trước đã.")
    db.update_project_voice(None, project_id, voice)
    if project.get("premise_json"):
        try:
            premise = Premise.model_validate_json(project["premise_json"])
            premise.giong_van = voice
            db.update_project_json(None, project_id, "premise_json",
                                   premise.model_dump())
        except ValueError:
            pass
    return {"voice": voice}


# ---------------------------------------------------------------------------
# Premise / Outline / Bible
# ---------------------------------------------------------------------------
@app.post("/api/projects/{project_id}/premise")
async def generate_premise(project_id: int) -> dict:
    project = _project_or_404(project_id)
    try:
        client = get_client(project["provider"])
        premise = await premise_mod.run_premise(
            client, None, project_id, project["idea"], project["genre"],
            project["voice"], project["length_kind"])
    except Exception as exc:  # noqa: BLE001
        raise _friendly_error(exc) from exc
    db.update_project_json(None, project_id, "premise_json",
                           premise.model_dump())
    return premise.model_dump()


@app.put("/api/projects/{project_id}/premise")
def save_premise(project_id: int, premise: Premise) -> dict:
    _project_or_404(project_id)
    db.update_project_json(None, project_id, "premise_json",
                           premise.model_dump())
    return premise.model_dump()


@app.post("/api/projects/{project_id}/outline")
async def generate_outline(project_id: int) -> dict:
    project = _project_or_404(project_id)
    premise = _load_premise(project)
    try:
        client = get_client(project["provider"])
        outline = await outline_mod.run_outline(
            client, None, project_id, premise, project["genre"],
            project["chapters_target"], project["target_words"])
    except Exception as exc:  # noqa: BLE001
        raise _friendly_error(exc) from exc
    db.update_project_json(None, project_id, "outline_json",
                           outline.model_dump())
    return outline.model_dump()


@app.put("/api/projects/{project_id}/outline")
def save_outline(project_id: int, outline: Outline) -> dict:
    _project_or_404(project_id)
    db.update_project_json(None, project_id, "outline_json",
                           outline.model_dump())
    return outline.model_dump()


@app.post("/api/projects/{project_id}/bible")
async def generate_bible(project_id: int) -> dict:
    project = _project_or_404(project_id)
    premise = _load_premise(project)
    outline = _load_outline(project)
    try:
        client = get_client(project["provider"])
        bible = await bible_mod.run_bible(
            client, None, project_id, premise, outline, project["genre"])
    except Exception as exc:  # noqa: BLE001
        raise _friendly_error(exc) from exc
    db.update_project_json(None, project_id, "bible_json",
                           bible.model_dump())
    return bible.model_dump()


@app.put("/api/projects/{project_id}/bible")
def save_bible(project_id: int, bible: Bible) -> dict:
    _project_or_404(project_id)
    db.update_project_json(None, project_id, "bible_json",
                           bible.model_dump())
    return bible.model_dump()


@app.post("/api/projects/{project_id}/crosscheck")
async def crosscheck_outline_bible(project_id: int) -> dict:
    """Đối chiếu outline với bible ngay sau khi tạo bible: AI so sánh,
    trả danh sách mâu thuẫn để người dùng sửa trước khi viết chương."""
    project = _project_or_404(project_id)
    premise = _load_premise(project)
    outline = _load_outline(project)
    bible = _load_bible(project)
    if bible is None:
        raise HTTPException(400, "Chưa tạo bible — bấm 'Tạo bible' trước.")
    try:
        client = get_client(project["provider"])
        report = await crosscheck_mod.run_crosscheck(
            client, None, project_id, premise, outline, bible)
    except Exception as exc:  # noqa: BLE001
        raise _friendly_error(exc) from exc
    return report.model_dump()


# ---------------------------------------------------------------------------
# Beat sheet + viết chương (streaming SSE) + bộ nhớ tự động
# ---------------------------------------------------------------------------
@app.post("/api/projects/{project_id}/chapters/{number}/beats")
async def generate_beats(project_id: int, number: int) -> dict:
    project = _project_or_404(project_id)
    premise = _load_premise(project)
    _, chapter = _outline_chapter(project, number)
    try:
        client = get_client(project["provider"])
        sheet = await beats_mod.run_beats(client, None, project_id,
                                          premise, chapter)
    except Exception as exc:  # noqa: BLE001
        raise _friendly_error(exc) from exc
    return sheet.model_dump()


@app.post("/api/projects/{project_id}/chapters/{number}/draft")
async def draft_chapter(project_id: int, number: int,
                        req: DraftRequest) -> StreamingResponse:
    project = _project_or_404(project_id)
    premise = _load_premise(project)
    outline, chapter = _outline_chapter(project, number)
    try:
        sheet = BeatSheet.model_validate(req.beats)
    except ValueError as exc:
        raise HTTPException(400, f"Beat sheet lỗi: {exc}") from exc

    bible_json = project.get("bible_json") or ""
    prev_summaries = [s for s in db.get_summaries(None, project_id)
                      if s.get("chuong", 0) < number]
    prev_context = memory_mod.build_previous_context(prev_summaries)
    # Outline các chương SAU chương hiện tại (mục 4 đợt v0.3.1): để
    # model biết ai còn vai ở chương sau và không viết chết/mất họ.
    outline_later = [c for c in outline.chapters
                     if c.so_chuong > number]

    async def event_stream():
        done_text = ""
        truncated = False
        try:
            client = get_client(project["provider"])
            async for event in draft_mod.draft_chapter_stream(
                    client, None, project_id, premise, chapter, sheet,
                    project["target_words"],
                    temperature=config.temperature(),
                    bible_json=bible_json, tom_tat_truoc=prev_context,
                    outline_later=outline_later):
                if "done" in event:
                    done = event["done"]
                    done_text = done["text"]
                    truncated = done.get("truncated", False)
                    chapter_id = db.save_chapter(
                        None, project_id, number, chapter.tieu_de,
                        json.dumps(sheet.model_dump(), ensure_ascii=False),
                        done["text"], done["word_count"])
                    done["chapter_id"] = chapter_id
                yield (f"data: {json.dumps(event, ensure_ascii=False)}\n\n")
        except Exception as exc:  # noqa: BLE001 - đẩy lỗi về UI qua SSE
            if isinstance(exc, ApiError):
                message = _friendly_error(exc).detail
            else:
                message = str(exc)[:500]
            payload = json.dumps({"error": message}, ensure_ascii=False)
            yield f"data: {payload}\n\n"
            return
        # Bản cụt không tóm tắt vào bộ nhớ: chương sau mà tin vào bản
        # cụt thì sẽ viết sai mạch truyện. Báo rõ để người dùng viết lại.
        if done_text and truncated:
            payload = json.dumps(
                {"memory_skipped": "Chương bị cắt cụt nên chưa cập nhật "
                 "bộ nhớ — hãy giảm số từ mục tiêu hoặc chia chương nhỏ "
                 "hơn rồi viết lại chương này."}, ensure_ascii=False)
            yield f"data: {payload}\n\n"
            return
        # Viết xong: tự cập nhật bộ nhớ (bước 6) để chương sau dùng.
        if done_text:
            try:
                client = get_client(project["provider"])
                summary = await memory_mod.run_summary(
                    client, None, project_id, number, done_text,
                    prev_summaries)
                db.save_chapter_summary(None, project_id, number,
                                        summary.model_dump())
                payload = json.dumps(
                    {"memory": summary.model_dump()}, ensure_ascii=False)
                yield f"data: {payload}\n\n"
            except Exception as exc:  # noqa: BLE001 - lỗi tóm tắt không
                # làm mất chương vừa viết; báo riêng để người dùng thử lại.
                payload = json.dumps(
                    {"memory_error": str(exc)[:300]}, ensure_ascii=False)
                yield f"data: {payload}\n\n"

    return StreamingResponse(event_stream(),
                             media_type="text/event-stream")


@app.get("/api/projects/{project_id}/chapters/{number}/versions")
def chapter_versions(project_id: int, number: int) -> list[dict]:
    _project_or_404(project_id)
    return db.list_chapter_versions(None, project_id, number)


# ---------------------------------------------------------------------------
# Biên tập chương
# ---------------------------------------------------------------------------
@app.post("/api/projects/{project_id}/chapters/{number}/edit")
async def edit_chapter(project_id: int, number: int) -> dict:
    project = _project_or_404(project_id)
    outline, chapter = _outline_chapter(project, number)
    saved = db.get_chapter(None, project_id, number)
    if not saved or not saved["content"]:
        raise HTTPException(400, f"Chương {number} chưa được viết.")
    bible = _load_bible(project)
    try:
        premise = _load_premise(project)
    except HTTPException:
        premise = None
    prev_summaries = [s for s in db.get_summaries(None, project_id)
                      if s.get("chuong", 0) < number]
    prev_context = memory_mod.build_previous_context(prev_summaries)
    # Outline các chương SAU chương hiện tại (mục 4 đợt v0.3.1).
    outline_later = [c for c in outline.chapters
                     if c.so_chuong > number]
    try:
        client = get_client(project["provider"])
        report = await edit_mod.run_edit(
            client, None, project_id, bible, prev_context, chapter,
            saved["content"], premise=premise,
            outline_later=outline_later)
    except Exception as exc:  # noqa: BLE001
        raise _friendly_error(exc) from exc
    return report.model_dump()


@app.post("/api/projects/{project_id}/chapters/{number}/apply-edit")
def apply_edit(project_id: int, number: int,
               req: ApplyEditRequest) -> dict:
    project = _project_or_404(project_id)
    _, chapter = _outline_chapter(project, number)
    saved = db.get_chapter(None, project_id, number)
    if not saved:
        raise HTTPException(400, f"Chương {number} chưa được viết.")
    content = req.content.strip()
    if not content:
        raise HTTPException(400, "Bản sửa trống.")
    # Bản sửa ngắn bất thường so với bản gốc (dưới một nửa) thì không lưu:
    # thường là AI đã cắt mất nội dung, lưu lại sẽ mất chương. Ngoại lệ:
    # người dùng tự sửa tay rồi bấm áp dụng với force=true — lúc đó họ
    # đã chủ động xác nhận vẫn lưu.
    original_words = draft_mod.count_words(saved["content"])
    revised_words = draft_mod.count_words(content)
    if (original_words >= 20 and revised_words * 2 < original_words
            and not req.force):
        raise HTTPException(
            400,
            f"Bản sửa quá ngắn so với bản gốc ({revised_words} từ so với "
            f"{original_words} từ) — có thể AI đã cắt mất nội dung. Hãy "
            f"bấm 'Biên tập chương' lại hoặc sửa tay trong ô chương.")
    chapter_id = db.save_chapter(
        None, project_id, number, chapter.tieu_de,
        saved["beats_json"], content, draft_mod.count_words(content))
    return {"chapter_id": chapter_id,
            "word_count": draft_mod.count_words(content)}


@app.post("/api/projects/{project_id}/chapters/{number}/refresh-memory")
async def refresh_chapter_memory(project_id: int, number: int) -> dict:
    """Cập nhật lại bộ nhớ cho một chương: chạy lại run_summary cho
    phiên bản mới nhất và ghi đè summary_json. Dùng sau khi người dùng
    sửa tay nội dung chương hoặc áp dụng bản sửa — khi đó tóm tắt cũ
    không còn khớp nội dung chương nữa."""
    project = _project_or_404(project_id)
    saved = db.get_chapter(None, project_id, number)
    if not saved or not saved["content"]:
        raise HTTPException(400, f"Chương {number} chưa được viết.")
    prev_summaries = [s for s in db.get_summaries(None, project_id)
                      if s.get("chuong", 0) < number]
    try:
        client = get_client(project["provider"])
        summary = await memory_mod.run_summary(
            client, None, project_id, number, saved["content"],
            prev_summaries)
    except Exception as exc:  # noqa: BLE001
        raise _friendly_error(exc) from exc
    db.save_chapter_summary(None, project_id, number,
                            summary.model_dump())
    return summary.model_dump()


# ---------------------------------------------------------------------------
# Xuất file
# ---------------------------------------------------------------------------
@app.get("/api/projects/{project_id}/export")
def export_project(project_id: int, format: str = "md"):
    project = _project_or_404(project_id)
    chapters = _latest_chapters(project_id)
    if not chapters:
        raise HTTPException(400, "Chưa có chương nào để xuất.")
    filename = exporter.export_filename(project, format)
    if format == "docx":
        doc = exporter.build_docx(project, chapters)
        buf = io.BytesIO()
        doc.save(buf)
        return Response(
            content=buf.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument"
                       ".wordprocessingml.document",
            headers={"Content-Disposition":
                     f'attachment; filename="{filename}"'})
    text = exporter.build_markdown(project, chapters)
    return PlainTextResponse(
        text, headers={"Content-Disposition":
                       f'attachment; filename="{filename}"'})


@app.get("/api/projects/{project_id}/token-log")
def token_log(project_id: int) -> dict:
    _project_or_404(project_id)
    return {"logs": db.get_token_logs(None, project_id),
            "total_cost_usd": db.total_cost(None, project_id)}


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


# Giao diện tĩnh (đặt cuối để không lấn API).
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True),
            name="static")
