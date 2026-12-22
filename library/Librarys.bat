@echo off
cd /d "%~dp0"

:: 只打开前端、后端两个窗口
start "Frontend" cmd /k "cd /d frontend && npm run dev"
start "Backend" cmd /k "python run.py"
