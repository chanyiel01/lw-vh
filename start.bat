@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
title lewei-vh  :8888
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
if not exist data mkdir data
rem 清理 1.0 版遗留的前端文件（lewei-vh 自己的文件，2.0 起不再使用）
for %%F in (web\index.html web\app.js web\app.css data\lv_patches.json) do if exist "%%F" del /q "%%F"

echo ==================================================
echo   lewei-vh  一键启动   端口 8888
echo ==================================================

rem ---------- 1. config.json：已有就不碰；没有才从原系统复制一次（只读源文件） ----------
if exist "config.json" (
  echo [1/5] config.json 已存在，直接使用（不会修改它）
  goto :cfg_ok
)
for %%D in ("%~dp0..\erp8888.20261121" "%USERPROFILE%\Desktop\8888\erp8888.20261121" "F:\vh.system\erp8888.20261121") do (
  if not exist "config.json" if exist "%%~D\config.json" (
    copy /y "%%~D\config.json" "config.json" >nul && echo [1/5] 首次从 %%~D 复制了 config.json
  )
)
if not exist "config.json" (
  echo [错误] 没找到原系统的 config.json。请手动复制一份到：%~dp0
  pause
  exit /b 1
)
:cfg_ok

rem ---------- 2. 选择 Python：优先用原系统的运行环境（依赖最全，含 Rust 模块 erp_rs；只运行，不写入） ----------
set "CHK=import psycopg2, openpyxl, flask"
set "PY="
for %%P in ("%~dp0..\erp8888.20261121\.venv\Scripts\python.exe" "%USERPROFILE%\Desktop\8888\erp8888.20261121\.venv\Scripts\python.exe" "F:\vh.system\erp8888.20261121\.venv\Scripts\python.exe" "%PY8888%" "F:\vh.system\sales\.venv\Scripts\python.exe" "%~dp0.venv\Scripts\python.exe") do (
  if not defined PY if exist "%%~P" (
    "%%~P" -c "%CHK%" >nul 2>nul && set "PY=%%~P"
  )
)
if defined PY goto :py_ok
echo [2/5] 没找到现成的运行环境，在本目录创建 .venv 并安装依赖（需要联网，只需一次）...
set "SYS="
where py >nul 2>nul && set "SYS=py -3"
if not defined SYS ( where python >nul 2>nul && set "SYS=python" )
if not defined SYS (
  echo [错误] 没有安装 Python 3.9+。请先安装：https://www.python.org/downloads/
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" %SYS% -m venv .venv
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
".venv\Scripts\python.exe" -c "%CHK%" >nul 2>nul && set "PY=%~dp0.venv\Scripts\python.exe"
if not defined PY (
  echo [错误] 依赖安装失败，请检查网络后重试。
  pause
  exit /b 1
)
:py_ok
echo [2/5] Python：%PY%

rem ---------- 3. lewei-vh 自己的 Rust 小内核（可选）：有 cargo 就离线编译；没有就用 Python 算法 ----------
if exist "bin\lewei_core.exe" (
  echo [3/5] Rust 内核已就绪
  goto :rust_ok
)
where cargo >nul 2>nul
if errorlevel 1 (
  echo [3/5] 没装 Rust，使用 Python 回退算法（结果相同，只是慢一点）
  goto :rust_ok
)
echo [3/5] 编译 Rust 内核（只需一次，约 1 分钟）...
pushd rust\lewei_core
cargo build --release --offline -q
popd
if exist "rust\lewei_core\target\release\lewei_core.exe" (
  if not exist bin mkdir bin
  copy /y "rust\lewei_core\target\release\lewei_core.exe" "bin\lewei_core.exe" >nul
  echo [3/5] Rust 内核编译完成
) else (
  echo [3/5] Rust 编译失败，改用 Python 回退算法
)
:rust_ok

rem ---------- 4. 停掉上一次的 lewei-vh，确认端口空闲 ----------
if exist "data\lewei.pid" (
  set /p OLDPID=<"data\lewei.pid"
  if defined OLDPID (
    tasklist /FI "PID eq !OLDPID!" 2>nul | findstr /i "python" >nul && taskkill /PID !OLDPID! /F >nul 2>nul
  )
  del /q "data\lewei.pid" >nul 2>nul
  timeout /t 1 >nul
)
set "PORT=8888"
for /f "usebackq delims=" %%p in (`"%PY%" -c "from lv.config import settings;print(settings()['port'])" 2^>nul`) do set "PORT=%%p"
netstat -ano | findstr /r /c:":%PORT% .*LISTENING" >nul
if not errorlevel 1 (
  echo [错误] 端口 %PORT% 被其他程序占用：
  netstat -ano | findstr /r /c:":%PORT% .*LISTENING"
  echo 关掉占用的程序，或在 lewei.json 里把 port 改成别的端口。
  pause
  exit /b 1
)
echo [4/5] 端口 %PORT% 空闲

rem ---------- 5. 启动并打开浏览器 ----------
echo [5/5] 同步原系统代码并启动... 浏览器会自动打开 http://127.0.0.1:%PORT%
echo        关闭本窗口 = 停止服务
start "" /b cmd /c "timeout /t 3 >nul & start "" http://127.0.0.1:%PORT%"
"%PY%" run.py
echo.
echo 服务已停止。
pause
