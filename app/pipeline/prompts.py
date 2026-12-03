"""Nạp prompt template từ thư mục prompts/ và điền biến.

Template là file .txt tiếng Việt, biến viết dạng {{ten_bien}}. Code
không hard-code prompt — muốn đổi cách viết thì sửa file trong prompts/.
"""
from __future__ import annotations

import os

PROMPTS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "prompts")


def load_prompt(name: str) -> str:
    path = os.path.join(PROMPTS_DIR, f"{name}.txt")
    with open(path, encoding="utf-8") as f:
        return f.read()


def render(template: str, **variables: str) -> str:
    """Thay {{ten_bien}} bằng giá trị. Biến nào chưa truyền thì báo lỗi
    ngay thay vì để AI nhận prompt còn nguyên {{...}}."""
    text = template
    for key, value in variables.items():
        text = text.replace("{{" + key + "}}", str(value))
    leftover = [part for part in text.split("{{")[1:]
                if "}}" in part]
    if leftover:
        raise ValueError(
            f"Prompt còn biến chưa điền: {{{{"
            f"{leftover[0].split('}}')[0]}}}}}")
    return text
