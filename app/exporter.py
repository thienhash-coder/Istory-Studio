"""Xuất truyện ra .md và .docx (chương mới nhất mỗi chương, theo thứ tự)."""
from __future__ import annotations

import re

from docx import Document

from . import db


def _safe_filename(title: str) -> str:
    """Tên file an toàn trên Windows: bỏ ký tự cấm, cắt ngắn."""
    name = re.sub(r'[\\/:*?"<>|]', "", title).strip()
    return name or "truyen"


def build_markdown(project: dict, chapters: list[dict]) -> str:
    """Nội dung file .md: tiêu đề, premise, rồi từng chương."""
    lines = [f"# {project['title']}", ""]
    if project.get("premise_json"):
        import json
        premise = json.loads(project["premise_json"])
        lines += [f"*{premise.get('logline', '')}*", "",
                  f"Thể loại: {project['genre']}", ""]
    for chapter in chapters:
        lines += [f"## Chương {chapter['number']}: {chapter['title']}", "",
                  chapter["content"].strip(), ""]
    return "\n".join(lines)


def build_docx(project: dict, chapters: list[dict]) -> Document:
    """Document .docx: tiêu đề lớn, premise in nghiêng, mỗi chương một
    Heading 1 rồi các đoạn văn (tách theo dòng trống)."""
    import json
    doc = Document()
    doc.add_heading(project["title"], level=0)
    if project.get("premise_json"):
        premise = json.loads(project["premise_json"])
        para = doc.add_paragraph(premise.get("logline", ""))
        for run in para.runs:
            run.italic = True
    for chapter in chapters:
        doc.add_heading(
            f"Chương {chapter['number']}: {chapter['title']}", level=1)
        for block in chapter["content"].split("\n"):
            block = block.strip()
            if block:
                doc.add_paragraph(block)
    return doc


def export_filename(project: dict, ext: str) -> str:
    return f"{_safe_filename(project['title'])}.{ext}"
