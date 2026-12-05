@echo off
setlocal
cd /d "%~dp0"
echo Pulling latest lewei-vh from GitHub (config.json / lewei.json / data are not touched)...
git pull --rebase origin main
if errorlevel 1 (
  echo [ERROR] git pull failed.
  pause
  exit /b 1
)
rem re-checkout .bat files so they get CRLF line endings
git checkout -- *.bat >nul 2>nul
echo OK - up to date. Run stop.bat if it is running, then start.bat.
pause
