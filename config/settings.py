"""myAIDE settings.

The API key is only ever touched through load_api_key / save_api_key so a
future secure-storage change stays confined to this module. (SPEC v0.2 - B4)
"""

import json
import os
from pathlib import Path

APP_NAME = "myAIDE"

# --- editor ---
EDITOR_FONT_FAMILIES = ["Consolas", "D2Coding", "Courier New", "monospace"]
EDITOR_FONT_SIZE = 12

# --- window ---
WINDOW_WIDTH = 1400
WINDOW_HEIGHT = 900
# explorer : editor : AI sidebar
SPLITTER_RATIO = (18, 52, 30)

# --- AI request limits (SPEC v0.2 - A5) ---
MAX_SELECTION_LINES = 400
MAX_SELECTION_CHARS = 8000
REQUEST_TIMEOUT_SEC = 60

# Lines of surrounding code sent with a fill-in request, each side of the
# caret. Enough for the local function; small enough to keep cost steady.
FILL_CONTEXT_LINES = 40

# --- file I/O (SPEC v0.2 - A5) ---
READ_ENCODINGS = ["utf-8", "cp949"]
WRITE_ENCODING = "utf-8"

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = ""


def config_dir() -> Path:
    """%APPDATA%/myAIDE - never the project folder."""
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / APP_NAME


def config_path() -> Path:
    return config_dir() / "settings.json"


def _read_file() -> dict:
    path = config_path()
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_file(data: dict) -> None:
    config_dir().mkdir(parents=True, exist_ok=True)
    with config_path().open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_settings() -> dict:
    """Environment variables take precedence over the settings file."""
    data = _read_file()
    return {
        "base_url": os.environ.get("OPENAI_BASE_URL")
        or data.get("base_url")
        or DEFAULT_BASE_URL,
        "api_key": os.environ.get("OPENAI_API_KEY") or data.get("api_key") or "",
        "model": os.environ.get("MYAIDE_MODEL") or data.get("model") or DEFAULT_MODEL,
    }


def save_settings(base_url: str, api_key: str, model: str) -> None:
    data = _read_file()
    data["base_url"] = base_url
    data["model"] = model
    data["api_key"] = api_key  # Alpha stores it in plain text (SPEC v0.2 - A6)
    _write_file(data)


def load_api_key() -> str:
    return load_settings()["api_key"]


def save_api_key(key: str) -> None:
    s = load_settings()
    save_settings(s["base_url"], key, s["model"])


def is_configured() -> bool:
    s = load_settings()
    return bool(s["api_key"] and s["model"] and s["base_url"])
