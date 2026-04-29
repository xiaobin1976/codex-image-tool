from __future__ import annotations

from datetime import datetime
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = APP_ROOT / "output"
LOG_DIR = APP_ROOT / "logs"
VENDOR_DIR = APP_ROOT / ".vendor"
LOCAL_CODEX_DIR = VENDOR_DIR / "codex-cli"
LOCAL_CODEX_CMD = LOCAL_CODEX_DIR / "node_modules" / ".bin" / "codex.cmd"
LOCAL_CODEX_JS = LOCAL_CODEX_DIR / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
CODEX_HOME = Path.home() / ".codex"
SESSIONS_ROOT = CODEX_HOME / "sessions"
GENERATED_IMAGES_ROOT = CODEX_HOME / "generated_images"
APP_LOG_FILE = LOG_DIR / "app.log"


def ensure_runtime_dirs() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    VENDOR_DIR.mkdir(parents=True, exist_ok=True)


def make_default_output_path() -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return OUTPUT_DIR / f"codex-image-{stamp}.png"
