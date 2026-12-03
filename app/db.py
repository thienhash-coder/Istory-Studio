"""SQLite lưu dự án, chương và log token (dùng sqlite3 chuẩn, không cần ORM).

Bảng:
- projects: một truyện (ý tưởng, thể loại, premise, outline dạng JSON).
- chapters: từng chương đã viết (nội dung, số từ, phiên bản).
- token_logs: mỗi lần gọi LLM — bước nào, model nào, bao nhiêu token,
  chi phí ước tính bao nhiêu.
"""
from __future__ import annotations

import json
import sqlite3
import time

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at INTEGER NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    idea TEXT NOT NULL DEFAULT '',
    genre TEXT NOT NULL DEFAULT '',
    voice TEXT NOT NULL DEFAULT '',
    length_kind TEXT NOT NULL DEFAULT 'ngan',
    target_words INTEGER NOT NULL DEFAULT 2000,
    chapters_target INTEGER NOT NULL DEFAULT 3,
    provider TEXT NOT NULL DEFAULT 'gemini',
    premise_json TEXT NOT NULL DEFAULT '',
    outline_json TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS chapters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    beats_json TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL DEFAULT '',
    word_count INTEGER NOT NULL DEFAULT 0,
    version INTEGER NOT NULL DEFAULT 1,
    created_at INTEGER NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects (id)
);
CREATE TABLE IF NOT EXISTS token_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    step TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL,
    created_at INTEGER NOT NULL
);
"""


def connect(db_path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | None = None) -> None:
    with connect(db_path) as conn:
        conn.executescript(SCHEMA)
        _ensure_columns(conn)


def _ensure_columns(conn: sqlite3.Connection) -> None:
    """Nâng cấp DB cũ (v0.1) lên v0.2: thêm cột bible_json / summary_json
    nếu chưa có, để file truyen.db đã tạo ở Giai đoạn 1 vẫn dùng được."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(projects)")}
    if "bible_json" not in cols:
        conn.execute("ALTER TABLE projects ADD COLUMN bible_json"
                     " TEXT NOT NULL DEFAULT ''")
    cols = {r[1] for r in conn.execute("PRAGMA table_info(chapters)")}
    if "summary_json" not in cols:
        conn.execute("ALTER TABLE chapters ADD COLUMN summary_json"
                     " TEXT NOT NULL DEFAULT ''")


def _now() -> int:
    return int(time.time())


def create_project(db_path: str | None, title: str, idea: str, genre: str,
                   voice: str, length_kind: str, target_words: int,
                   chapters_target: int, provider: str) -> int:
    with connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO projects (created_at, title, idea, genre, voice,"
            " length_kind, target_words, chapters_target, provider)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (_now(), title, idea, genre, voice, length_kind, target_words,
             chapters_target, provider))
        return cur.lastrowid


def get_project(db_path: str | None, project_id: int) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return dict(row) if row else None


def list_projects(db_path: str | None) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM projects ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]


def update_project_json(db_path: str | None, project_id: int,
                        field: str, value: dict) -> None:
    """Lưu premise_json / outline_json / bible_json (chỉ ba trường này)."""
    if field not in ("premise_json", "outline_json", "bible_json"):
        raise ValueError(f"Không cho sửa trường {field!r}.")
    with connect(db_path) as conn:
        conn.execute(
            f"UPDATE projects SET {field} = ? WHERE id = ?",
            (json.dumps(value, ensure_ascii=False), project_id))


def save_chapter(db_path: str | None, project_id: int, number: int,
                 title: str, beats_json: str, content: str,
                 word_count: int) -> int:
    """Lưu chương mới. Viết lại cùng số chương thì tăng version, giữ bản
    cũ (lịch sử phiên bản xem ở giai đoạn giao diện đầy đủ). Version mới
    kế thừa summary_json của bản trước để chương không biến mất khỏi bộ
    nhớ sau khi viết lại hay áp dụng bản sửa (xem get_summaries).
    Lưu ý: nếu bản viết lại bị cắt cụt thì tóm tắt kế thừa vẫn mô tả
    bản cũ — chấp nhận được vì giao diện đã hiện cảnh báo cắt cụt và
    bản cụt không được tóm tắt lại vào bộ nhớ."""
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT version, summary_json FROM chapters"
            " WHERE project_id = ? AND number = ?"
            " ORDER BY version DESC LIMIT 1",
            (project_id, number)).fetchone()
        version = (row["version"] + 1) if row else 1
        summary_json = row["summary_json"] if row else ""
        cur = conn.execute(
            "INSERT INTO chapters (project_id, number, title, beats_json,"
            " content, word_count, version, summary_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (project_id, number, title, beats_json, content, word_count,
             version, summary_json, _now()))
        return cur.lastrowid


def get_chapter(db_path: str | None, project_id: int,
                number: int) -> dict | None:
    """Bản mới nhất của một chương."""
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM chapters WHERE project_id = ? AND number = ?"
            " ORDER BY version DESC LIMIT 1",
            (project_id, number)).fetchone()
        return dict(row) if row else None


def list_chapters(db_path: str | None, project_id: int) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM chapters WHERE project_id = ?"
            " ORDER BY number, version DESC",
            (project_id,)).fetchall()
        return [dict(r) for r in rows]


def log_token(db_path: str | None, project_id: int, step: str,
              provider: str, model: str, prompt_tokens: int,
              completion_tokens: int, cost_usd: float | None) -> None:
    with connect(db_path) as conn:
        conn.execute(
            "INSERT INTO token_logs (project_id, step, provider, model,"
            " prompt_tokens, completion_tokens, cost_usd, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (project_id, step, provider, model, prompt_tokens,
             completion_tokens, cost_usd, _now()))


def update_project_voice(db_path: str | None, project_id: int,
                         voice: str) -> None:
    """Đổi giọng văn của truyện (áp cho các chương viết mới/viết lại)."""
    with connect(db_path) as conn:
        conn.execute("UPDATE projects SET voice = ? WHERE id = ?",
                     (voice, project_id))


def save_chapter_summary(db_path: str | None, project_id: int,
                         number: int, summary: dict) -> None:
    """Ghi tóm tắt bộ nhớ vào bản mới nhất của chương."""
    with connect(db_path) as conn:
        conn.execute(
            "UPDATE chapters SET summary_json = ?"
            " WHERE id = (SELECT id FROM chapters"
            " WHERE project_id = ? AND number = ?"
            " ORDER BY version DESC LIMIT 1)",
            (json.dumps(summary, ensure_ascii=False), project_id, number))


def get_summaries(db_path: str | None, project_id: int) -> list[dict]:
    """Tóm tắt các chương đã viết (bản mới nhất mỗi chương, theo thứ tự)."""
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT number, summary_json FROM chapters"
            " WHERE project_id = ? AND summary_json != ''"
            " AND id IN (SELECT MAX(id) FROM chapters"
            " WHERE project_id = ? GROUP BY number)"
            " ORDER BY number",
            (project_id, project_id)).fetchall()
        out = []
        for row in rows:
            try:
                out.append(json.loads(row["summary_json"]))
            except ValueError:
                continue
        return out


def list_chapter_versions(db_path: str | None, project_id: int,
                          number: int) -> list[dict]:
    """Lịch sử phiên bản của một chương (mới nhất trước)."""
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT id, version, word_count, created_at, content"
            " FROM chapters WHERE project_id = ? AND number = ?"
            " ORDER BY version DESC",
            (project_id, number)).fetchall()
        return [dict(r) for r in rows]


def get_token_logs(db_path: str | None, project_id: int) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM token_logs WHERE project_id = ?"
            " ORDER BY id",
            (project_id,)).fetchall()
        return [dict(r) for r in rows]


def total_cost(db_path: str | None, project_id: int) -> float:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) AS total FROM token_logs"
            " WHERE project_id = ?",
            (project_id,)).fetchone()
        return float(row["total"])
