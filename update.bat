@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 从 GitHub 拉取最新 lewei-vh（不会改动 config.json / lewei.json / data）
git pull --rebase origin main || (echo [错误] 拉取失败 & pause & exit /b 1)
echo OK：已是最新。双击 start.bat 启动（运行中的话先 stop.bat）。
pause
