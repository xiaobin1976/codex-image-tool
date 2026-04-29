# Codex 出图

一个面向 Windows 的本地桌面小工具：

- 输入一句画面需求
- 自动优化提示词
- 调用本机 Codex CLI 生成图片
- 显示缩略图，支持放大预览和另存为
- 启动时自动检测 Codex 状态

## 特性

- `Python + PySide6` 桌面界面
- 自动安装项目内独立 Codex CLI，绕开 Windows Store 路径限制
- 优先复用本机已有 Codex 登录态
- 支持提示词优化、图片预览、打开文件夹、另存为

## 启动

双击 `启动Codex出图.bat`

它会自动执行：

1. 创建 `.venv`
2. 安装 Python 依赖
3. 安装项目内本地 Codex CLI
4. 启动桌面程序

## 环境要求

- Windows
- Python 3.11+
- Node.js / npm
- 本机已经登录过 Codex

## 目录

- `app/`：主程序
- `output/`：生成图片输出目录
- `logs/`：运行日志
- `requirements.txt`：Python 依赖
- `启动Codex出图.bat`：启动脚本

## 说明

本项目优先使用项目内独立安装的 Codex CLI：

- `.vendor/codex-cli/node_modules/.bin/codex.cmd`

这样做的目的是避免部分 Windows 环境下 `WindowsApps` 路径中的 `codex.exe` 无法被外部 GUI 进程直接调用的问题。
