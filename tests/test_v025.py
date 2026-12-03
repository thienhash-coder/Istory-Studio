"""Test đợt v0.2.5 — 2 mục theo review của Claude trên tag v0.2.4.

Chạy offline (không gọi API thật). Mỗi mục có test tái hiện trước
(FAIL khi chưa sửa, PASS sau khi sửa).
Chạy:
    python tests/test_v025.py
"""
from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TMPDIR = tempfile.mkdtemp()
os.environ["ISTORY_SETTINGS_FILE"] = os.path.join(TMPDIR, "settings.json")
os.environ["ISTORY_DB_PATH"] = os.path.join(TMPDIR, "truyen.db")


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'OK' if cond else 'FAIL'}] {name} {detail}")
    assert cond, f"{name} {detail}"


def test_item2_friendly_error_keeps_real_wait() -> None:
    """Mục 2: _friendly_error giữ nguyên câu "Hết lượt gọi API, thử lại
    sau X" khi lỗi 429 đã có sẵn thời gian chờ thật — base.py báo đúng
    "thử lại sau 24 giờ" nhưng _friendly_error trong main.py thay bằng
    câu cố định "thử lại sau ít phút", dẫn dắt sai người dùng hết quota
    ngày."""
    from app.llm.base import ApiError  # noqa: E402
    from app.main import _friendly_error  # noqa: E402

    exc = ApiError(429, "Hết lượt gọi API, thử lại sau 24 giờ.",
                   retry_after=86400)
    check("429 có sẵn thời gian chờ thật (24 giờ) thì giữ nguyên câu đó",
          _friendly_error(exc).detail
          == "Hết lượt gọi API, thử lại sau 24 giờ.",
          f"({_friendly_error(exc).detail})")
    exc2 = ApiError(429, "Hết lượt gọi API, thử lại sau 2 phút.",
                    retry_after=90)
    check("429 có sẵn thời gian chờ thật (2 phút) thì giữ nguyên câu đó",
          _friendly_error(exc2).detail
          == "Hết lượt gọi API, thử lại sau 2 phút.",
          f"({_friendly_error(exc2).detail})")
    exc3 = ApiError(429, "Too Many Requests")
    check("429 chung chung (không có thời gian chờ thật) vẫn dùng câu "
          "cố định",
          _friendly_error(exc3).detail
          == "Hết lượt gọi / quá giới hạn — thử lại sau ít phút.",
          f"({_friendly_error(exc3).detail})")


def main() -> None:
    test_item2_friendly_error_keeps_real_wait()
    print("\nTất cả test v0.2.5 đều đạt.")


if __name__ == "__main__":
    main()
