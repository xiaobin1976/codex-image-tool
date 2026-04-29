from __future__ import annotations

import base64
import json
import re
from pathlib import Path


IMAGE_MAGIC_PREFIXES: dict[str, str] = {
    "iVBORw0KGgo": ".png",
    "/9j/": ".jpg",
    "UklGR": ".webp",
}

MIN_BLOB_LENGTH = 200
BASE64_BLOB_PATTERN = re.compile(r'"([A-Za-z0-9+/=]{' + str(MIN_BLOB_LENGTH) + r',})"')


def find_best_image_blob(session_paths: list[Path]) -> tuple[str, str] | None:
    best: tuple[str, str, int] | None = None
    for session_path in session_paths:
        try:
            text = session_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            flat = json.dumps(obj, ensure_ascii=False)
            for match in BASE64_BLOB_PATTERN.finditer(flat):
                blob = match.group(1)
                for magic, extension in IMAGE_MAGIC_PREFIXES.items():
                    if blob.startswith(magic):
                        if best is None or len(blob) > best[2]:
                            best = (blob, extension, len(blob))
                        break
    if best is None:
        return None
    return best[0], best[1]


def extract_image_from_sessions(session_paths: list[Path], out_path: Path) -> Path:
    result = find_best_image_blob(session_paths)
    if result is None:
        raise RuntimeError("没有在新的 Codex session rollout 中找到图片 payload。")

    blob, _extension = result
    image_bytes = base64.b64decode(blob)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(image_bytes)
    return out_path
