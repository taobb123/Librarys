@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo 未找到虚拟环境: .venv\Scripts\python.exe
  echo 请先运行 setup.bat 安装运行环境。
  pause
  exit /b 1
)

:: 只打开前端、后端两个窗口，不启动 MySQL
start "Frontend" cmd /k "cd /d frontend && npm run dev"
start "Backend" cmd /k ".venv\Scripts\python.exe run.py"
