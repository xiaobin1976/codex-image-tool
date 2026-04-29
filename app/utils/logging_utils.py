from __future__ import annotations

import logging

from .paths import APP_LOG_FILE, ensure_runtime_dirs


def configure_logging() -> None:
    ensure_runtime_dirs()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(APP_LOG_FILE, encoding="utf-8"),
        ],
    )
