@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ========================================
echo 图书天堂 - 安装运行环境
echo 不安装、不启动 MySQL
echo ========================================

where python >nul 2>nul
if errorlevel 1 (
  echo 未找到 Python。请先安装 Python 3.12.x，并勾选 Add to PATH。
  pause
  exit /b 1
)

where node >nul 2>nul
if errorlevel 1 (
  echo 未找到 Node.js。请先安装 Node.js 22.12 或更高版本。
  pause
  exit /b 1
)

where npm >nul 2>nul
if errorlevel 1 (
  echo 未找到 npm。请重新安装 Node.js。
  pause
  exit /b 1
)

echo.
echo [1/5] 当前版本
python --version
node --version
call npm --version

echo.
echo [2/5] 准备 Python 虚拟环境
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 (
    echo 创建虚拟环境失败。
    pause
    exit /b 1
  )
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
  echo 升级 pip 失败。
  pause
  exit /b 1
)

".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo 安装 Python 依赖失败。
  pause
  exit /b 1
)

echo.
echo [3/5] 安装前端依赖
pushd frontend
if not exist ".env" (
  echo VITE_API_BASE_URL=http://localhost:5001> .env
)
call npm install
if errorlevel 1 (
  echo 安装前端依赖失败。
  popd
  pause
  exit /b 1
)
popd

echo.
echo [4/5] 检查数据文件
if not exist "data\library.sqlite" (
  echo 未找到 data\library.sqlite
  echo 请从原机器复制该文件到 library\data\ 后再继续。
) else (
  echo 已找到 data\library.sqlite
  if exist "F:\Books" (
    ".venv\Scripts\python.exe" remap_books_path.py --books-path "F:\Books"
  ) else (
    echo 未找到 F:\Books。若书库在其他目录，请执行:
    echo   .venv\Scripts\python.exe remap_books_path.py --books-path "你的书库目录"
  )
)

echo.
echo [5/5] 创建桌面快捷方式
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$desktop = [Environment]::GetFolderPath('Desktop');" ^
  "$shell = New-Object -ComObject WScript.Shell;" ^
  "$lnk = $shell.CreateShortcut((Join-Path $desktop '图书天堂.lnk'));" ^
  "$lnk.TargetPath = '%~dp0Librarys.bat';" ^
  "$lnk.WorkingDirectory = '%~dp0';" ^
  "$lnk.WindowStyle = 1;" ^
  "$lnk.Description = '启动图书天堂（前端 + 后端，不启动 MySQL）';" ^
  "$lnk.Save();" ^
  "Write-Host ('已创建: ' + (Join-Path $desktop '图书天堂.lnk'))"

echo.
".venv\Scripts\python.exe" check_runtime.py
echo.
echo 安装完成。之后可双击桌面“图书天堂”，或运行 Librarys.bat。
echo 详细复原步骤见 RESTORE.md
if /I not "%~1"=="--yes" pause
