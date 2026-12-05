@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"
set "P="
if exist "data\lewei.pid" set /p P=<"data\lewei.pid"
if defined P (
  tasklist /FI "PID eq !P!" 2>nul | findstr /i "python" >nul && taskkill /PID !P! /F >nul 2>nul
  del /q "data\lewei.pid" >nul 2>nul
)
taskkill /IM lewei_core.exe /F >nul 2>nul
echo lewei-vh 已停止
timeout /t 2 >nul
