"""Cài đặt lưu CỤC BỘ trên máy người dùng (mẫu theo TMP Studio).

API key (Gemini / DeepSeek) do người dùng nhập trong giao diện web (mục
Cài đặt) và chỉ lưu trong file settings.json ngay trong thư mục dự án —
không gửi đi đâu khác ngoài API của chính nhà cung cấp đó, không ghi vào
log, không hiện lại trong API trả về (chỉ trả về "đã lưu hay chưa").

Thứ tự ưu tiên khi lấy key/model: tham số truyền vào hàm > biến môi
trường (ISTORY_*) > file settings.json.
"""
from __future__ import annotations

import json
import os

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Nạp file .env trong thư mục tool (nếu có) để biến môi trường trong đó
# có tác dụng — README và .env.example vẫn bảo sao chép thành .env nhưng
# trước đây không chỗ nào nạp file này. override=False (mặc định): biến
# môi trường đã có sẵn không bị ghi đè.
load_dotenv(os.path.join(BASE_DIR, ".env"))

# Cho phép test trỏ settings/db sang file tạm (tránh làm bẩn thư mục tool).
SETTINGS_FILE = os.environ.get(
    "ISTORY_SETTINGS_FILE", os.path.join(BASE_DIR, "settings.json"))
DB_PATH = os.environ.get(
    "ISTORY_DB_PATH", os.path.join(BASE_DIR, "truyen.db"))

DEFAULTS = {
    "provider": "gemini",
    "gemini_api_key": "",
    "deepseek_api_key": "",
    "gemini_model": "gemini-3.5-flash-lite",
    "deepseek_model": "deepseek-flash",
    "gemini_max_output_tokens": "32768",
    "deepseek_max_tokens": "32768",
    "temperature": "0.7",
    "host": "127.0.0.1",
    "port": "8000",
}

ENV_KEYS = {
    "provider": "ISTORY_PROVIDER",
    "gemini_api_key": "ISTORY_GEMINI_API_KEY",
    "deepseek_api_key": "ISTORY_DEEPSEEK_API_KEY",
    "gemini_model": "ISTORY_GEMINI_MODEL",
    "deepseek_model": "ISTORY_DEEPSEEK_MODEL",
    "gemini_max_output_tokens": "ISTORY_GEMINI_MAX_OUTPUT_TOKENS",
    "deepseek_max_tokens": "ISTORY_DEEPSEEK_MAX_TOKENS",
    "temperature": "ISTORY_TEMPERATURE",
    "host": "ISTORY_HOST",
    "port": "ISTORY_PORT",
}

# Giới hạn output tối đa mỗi provider cho phép (Gemini Flash-Lite 65536,
# DeepSeek 384000 — tài liệu chính thức của DeepSeek: max_tokens từ 1
# đến 384K). Giá trị cấu hình vượt quá sẽ bị kẹp về mức này.
MAX_OUTPUT_TOKENS = {"gemini": 65536, "deepseek": 384000}

PROVIDERS = {
    "gemini": {"label": "Gemini"},
    "deepseek": {"label": "DeepSeek"},
}


def load_settings() -> dict:
    """Đọc settings.json (thiếu file thì trả về mặc định)."""
    data = dict(DEFAULTS)
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            stored = json.load(f)
        for key in DEFAULTS:
            if key in stored and isinstance(stored[key], str):
                data[key] = stored[key]
    except (FileNotFoundError, ValueError):
        pass
    return data


def save_settings(patch: dict) -> dict:
    """Ghi đè từng trường trong settings.json. Trả về bản công khai
    (không chứa giá trị key). Chỉ nhận các key đã biết."""
    data = load_settings()
    for key in DEFAULTS:
        if key in patch and isinstance(patch[key], str):
            data[key] = patch[key].strip()
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return public_settings()


def _value(name: str, explicit: str | None = None) -> str:
    """Giá trị cài đặt: explicit > biến môi trường > settings.json.
    Biến môi trường đọc ISTORY_* trước; nếu không có thì đọc TRUYEN_*
    (tên cũ ở v0.2) làm dự phòng, để file .env viết theo mẫu v0.2 không
    bị bỏ qua lặng lẽ."""
    if explicit:
        return explicit.strip()
    env_name = ENV_KEYS.get(name)
    if env_name and os.environ.get(env_name):
        return os.environ[env_name].strip()
    legacy_name = env_name.replace("ISTORY_", "TRUYEN_", 1) \
        if env_name else None
    if legacy_name and os.environ.get(legacy_name):
        return os.environ[legacy_name].strip()
    return load_settings().get(name, DEFAULTS.get(name, ""))


def get_key(provider: str, explicit: str | None = None) -> str:
    """API key cho provider (chuỗi rỗng nếu chưa có). KHÔNG log giá trị này."""
    name = {"gemini": "gemini_api_key",
            "deepseek": "deepseek_api_key"}.get(provider)
    if not name:
        return ""
    return _value(name, explicit)


def model_for(provider: str, explicit: str | None = None) -> str:
    name = {"gemini": "gemini_model",
            "deepseek": "deepseek_model"}.get(provider)
    if not name:
        return ""
    return _value(name, explicit) or DEFAULTS[name]


def temperature() -> float:
    try:
        return float(_value("temperature") or 0.7)
    except ValueError:
        return 0.7


def max_output_tokens(provider: str) -> int:
    """Giới hạn token đầu ra cho provider. Giá trị lỗi/chưa đặt thì về
    mặc định; vượt giới hạn provider cho phép thì kẹp lại."""
    name = {"gemini": "gemini_max_output_tokens",
            "deepseek": "deepseek_max_tokens"}.get(provider)
    if not name:
        return 8192
    try:
        value = int(_value(name) or 0)
    except ValueError:
        value = 0
    if value <= 0:
        value = int(DEFAULTS[name])
    return max(1, min(value, MAX_OUTPUT_TOKENS[provider]))


def has_key(provider: str) -> bool:
    return bool(get_key(provider))


def public_settings() -> dict:
    """Bản cài đặt trả về cho UI: KHÔNG chứa key, chỉ báo đã lưu hay chưa."""
    data = load_settings()
    return {
        "provider": data["provider"],
        "gemini_model": data["gemini_model"],
        "deepseek_model": data["deepseek_model"],
        "temperature": data["temperature"],
        "host": data["host"],
        "port": data["port"],
        "has_key": {
            "gemini": bool(_value("gemini_api_key")),
            "deepseek": bool(_value("deepseek_api_key")),
        },
    }
