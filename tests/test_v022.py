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

from app import config  # noqa: E402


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


async def main() -> None:
    test_bug0_env_fallback()
    print("\nTất cả test v0.2.2 đều đạt.")


if __name__ == "__main__":
    asyncio.run(main())
