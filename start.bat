@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [错误] 未找到虚拟环境，请先运行: uv sync
    pause
    exit /b 1
)

if "%~1"=="" (
    echo 启动控制面板: http://127.0.0.1:8000
    ".venv\Scripts\python.exe" main.py
) else (
    ".venv\Scripts\python.exe" main.py %*
)

pause
