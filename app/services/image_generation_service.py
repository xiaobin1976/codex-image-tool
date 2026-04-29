from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .codex_status_service import detect_status, resolve_codex_command
from .session_extract_service import extract_image_from_sessions
from ..utils.paths import GENERATED_IMAGES_ROOT, SESSIONS_ROOT, make_default_output_path


ProgressCallback = Callable[[str], None]


@dataclass(slots=True)
class GenerationResult:
    output_path: Path
    prompt_used: str
    stdout_tail: str


def _snapshot_rollouts() -> set[Path]:
    return {
        path
        for path in SESSIONS_ROOT.rglob("rollout-*.jsonl")
        if path.is_file()
    } if SESSIONS_ROOT.exists() else set()


def _snapshot_generated_images() -> set[Path]:
    allowed = {".png", ".jpg", ".jpeg", ".webp"}
    return {
        path
        for path in GENERATED_IMAGES_ROOT.rglob("*")
        if path.is_file() and path.suffix.lower() in allowed
    } if GENERATED_IMAGES_ROOT.exists() else set()


def _tail(text: str, limit: int = 2000) -> str:
    return text[-limit:] if len(text) > limit else text


def generate_image(
    prompt: str,
    out_path: Path | None = None,
    timeout_sec: int = 300,
    progress: ProgressCallback | None = None,
) -> GenerationResult:
    status = detect_status()
    if status.state == "blocked":
        raise RuntimeError(status.detail)
    if status.state in {"not_installed", "data_only"}:
        raise RuntimeError(status.detail)

    command = resolve_codex_command()
    if not command:
        raise RuntimeError("没有找到可调用的 codex 命令。")

    target_path = out_path or make_default_output_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    before_rollouts = _snapshot_rollouts()
    before_generated_images = _snapshot_generated_images()

    if progress:
        progress("正在调用 Codex CLI...")

    instruction = (
        "Use the imagegen tool to generate the image for the following request.\n"
        "Requirements: generate the image directly, return only the image, no explanation.\n\n"
        f"Request:\n{prompt}"
    )

    args = [
        command,
        "exec",
        "--skip-git-repo-check",
        "--sandbox",
        "read-only",
        "--color",
        "never",
        "--enable",
        "image_generation",
    ]

    try:
        result = subprocess.run(
            args,
            input=instruction,
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            check=False,
        )
    except PermissionError as exc:
        raise RuntimeError(
            "系统拒绝外部进程直接调用 codex。"
            " 这通常意味着当前安装的是 Store/App 版 Codex CLI。"
        ) from exc
    except FileNotFoundError as exc:
        raise RuntimeError("codex 命令不存在或无法执行。") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Codex 生成超时，请稍后重试。") from exc
    except OSError as exc:
        raise RuntimeError(f"调用 Codex 时发生系统错误：{exc}") from exc

    stdout_tail = _tail(result.stdout)
    stderr_tail = _tail(result.stderr)

    if result.returncode != 0:
        raise RuntimeError(
            "Codex 生成失败。\n\n"
            f"返回码：{result.returncode}\n"
            f"stderr:\n{stderr_tail or '(empty)'}"
        )

    if progress:
        progress("正在提取生成图片...")

    after_generated_images = _snapshot_generated_images()
    new_generated_images = sorted(
        after_generated_images - before_generated_images,
        key=lambda item: item.stat().st_mtime,
    )
    if new_generated_images:
        latest = new_generated_images[-1]
        shutil.copy2(latest, target_path)
        return GenerationResult(
            output_path=target_path,
            prompt_used=prompt,
            stdout_tail=stdout_tail,
        )

    after_rollouts = _snapshot_rollouts()
    new_rollouts = sorted(after_rollouts - before_rollouts)
    if not new_rollouts:
        raise RuntimeError(
            "Codex 已执行完成，但没有找到新的 rollout 文件，也没有发现新的 generated_images 输出。"
        )

    extract_image_from_sessions(new_rollouts, target_path)
    return GenerationResult(
        output_path=target_path,
        prompt_used=prompt,
        stdout_tail=stdout_tail,
    )
