@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Creating virtual environment...
  python -m venv .venv
)

call ".venv\Scripts\activate.bat"

echo [2/3] Installing dependencies...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo Failed to install dependencies.
  pause
  exit /b 1
)

if not exist ".vendor\codex-cli\node_modules\.bin\codex.cmd" (
  echo [2.5/3] Installing local Codex CLI...
  npm install @openai/codex@0.125.0 --prefix .vendor\codex-cli
  if errorlevel 1 (
    echo Failed to install local Codex CLI.
    pause
    exit /b 1
  )
)

echo [3/3] Launching app...
python -m app.main
if errorlevel 1 (
  echo App exited with an error.
  pause
)

endlocal
