from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..utils.paths import (
    CODEX_HOME,
    GENERATED_IMAGES_ROOT,
    LOCAL_CODEX_CMD,
    SESSIONS_ROOT,
)


@dataclass(slots=True)
class CodexStatus:
    state: str
    summary: str
    detail: str
    codex_command: str | None
    auth_exists: bool
    sessions_exists: bool
    generated_images_exists: bool


def _first_existing(paths: list[str]) -> str | None:
    for item in paths:
        if item and Path(item).exists():
            return item
    return None


def _resolve_from_where() -> str | None:
    try:
        result = subprocess.run(
            ["where", "codex"],
            capture_output=True,
            text=True,
            timeout=6,
            check=False,
        )
    except OSError:
        return None

    if result.returncode != 0:
        return None

    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    return _first_existing(lines)


def _resolve_windowsapps_hint() -> str | None:
    local = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        str(Path(local) / "Microsoft" / "WindowsApps" / "codex.exe"),
        str(Path(local) / "Microsoft" / "WindowsApps" / "codex"),
        str(Path(r"C:\Program Files\WindowsApps") / "OpenAI.Codex_26.422.3464.0_x64__2p2nqsd0c76g0" / "app" / "resources" / "codex.exe"),
        str(Path(r"C:\Program Files\WindowsApps") / "OpenAI.Codex_26.422.3464.0_x64__2p2nqsd0c76g0" / "app" / "resources" / "codex.EXE"),
    ]
    return _first_existing(candidates)


def resolve_codex_command() -> str | None:
    explicit = os.environ.get("CODEX_COMMAND")
    if explicit and Path(explicit).exists():
        return explicit

    if LOCAL_CODEX_CMD.exists():
        return str(LOCAL_CODEX_CMD)

    which_result = shutil.which("codex")
    if which_result:
        return which_result

    where_result = _resolve_from_where()
    if where_result:
        return where_result

    return _resolve_windowsapps_hint()


def detect_status(timeout_sec: int = 8) -> CodexStatus:
    command = resolve_codex_command()
    auth_exists = (CODEX_HOME / "auth.json").exists()
    sessions_exists = SESSIONS_ROOT.exists()
    generated_images_exists = GENERATED_IMAGES_ROOT.exists()

    if command is None and not auth_exists:
        return CodexStatus(
            state="not_installed",
            summary="未检测到 Codex",
            detail="没有找到可识别的 Codex CLI 安装，也没有检测到本地登录数据。",
            codex_command=None,
            auth_exists=auth_exists,
            sessions_exists=sessions_exists,
            generated_images_exists=generated_images_exists,
        )

    if command is None and auth_exists:
        return CodexStatus(
            state="data_only",
            summary="发现了登录数据，但没找到可调用的 CLI",
            detail=(
                "本地存在 `.codex/auth.json` 和会话数据，说明你已经使用过 Codex。"
                " 但当前程序没有找到可直接调用的 `codex` 命令。"
            ),
            codex_command=None,
            auth_exists=auth_exists,
            sessions_exists=sessions_exists,
            generated_images_exists=generated_images_exists,
        )

    try:
        result = subprocess.run(
            [command, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            check=False,
        )
    except PermissionError:
        return CodexStatus(
            state="blocked",
            summary="已识别 Codex，但当前安装方式拦截了外部调用",
            detail=(
                f"已找到 Codex 路径：{command}。同时也检测到了本地登录痕迹。"
                " 但当前外部 GUI 进程直接调用它时被 Windows 拒绝访问。"
                " 这通常说明你现在用的是 Store/App 版路径，程序能识别到它，"
                " 但还不能把它当成稳定的 CLI 后端直接拉起。"
            ),
            codex_command=command,
            auth_exists=auth_exists,
            sessions_exists=sessions_exists,
            generated_images_exists=generated_images_exists,
        )
    except FileNotFoundError:
        return CodexStatus(
            state="not_installed",
            summary="找到了命令线索，但目标不可执行",
            detail=f"程序解析到了 Codex 路径，但实际拉起失败：{command}",
            codex_command=command,
            auth_exists=auth_exists,
            sessions_exists=sessions_exists,
            generated_images_exists=generated_images_exists,
        )
    except subprocess.TimeoutExpired:
        return CodexStatus(
            state="timeout",
            summary="Codex 状态检测超时",
            detail="`codex --version` 在预期时间内没有返回结果。",
            codex_command=command,
            auth_exists=auth_exists,
            sessions_exists=sessions_exists,
            generated_images_exists=generated_images_exists,
        )
    except OSError as exc:
        return CodexStatus(
            state="error",
            summary="Codex 状态检测异常",
            detail=f"调用 Codex 时发生系统错误：{exc}",
            codex_command=command,
            auth_exists=auth_exists,
            sessions_exists=sessions_exists,
            generated_images_exists=generated_images_exists,
        )

    text = f"{result.stdout}\n{result.stderr}".lower()
    if result.returncode == 0:
        if auth_exists:
            return CodexStatus(
                state="ready",
                summary="Codex 已连接",
                detail=f"已识别并可调用 Codex：{command}",
                codex_command=command,
                auth_exists=auth_exists,
                sessions_exists=sessions_exists,
                generated_images_exists=generated_images_exists,
            )
        return CodexStatus(
            state="cli_only",
            summary="Codex CLI 可用，但没有检测到登录痕迹",
            detail="CLI 可以运行，但本地没有识别到 `auth.json`，可能还没登录。",
            codex_command=command,
            auth_exists=auth_exists,
            sessions_exists=sessions_exists,
            generated_images_exists=generated_images_exists,
        )

    if "login" in text or "auth" in text or "sign in" in text:
        return CodexStatus(
            state="not_logged_in",
            summary="Codex 需要重新登录",
            detail="CLI 可以拉起，但返回内容显示当前还需要登录或刷新授权。",
            codex_command=command,
            auth_exists=auth_exists,
            sessions_exists=sessions_exists,
            generated_images_exists=generated_images_exists,
        )

    return CodexStatus(
        state="warning",
        summary="Codex 已识别，但状态不够明确",
        detail=(
            f"`codex --version` 返回码为 {result.returncode}。"
            " 程序仍然认出了它，但建议先确认安装方式和登录状态。"
        ),
        codex_command=command,
        auth_exists=auth_exists,
        sessions_exists=sessions_exists,
        generated_images_exists=generated_images_exists,
    )
