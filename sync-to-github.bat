@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"
set "REPO=https://github.com/chanyiel01/lw-vh.git"
set "BR=main"
echo ==================================================
echo   lewei-vh  同步到 GitHub（私有仓库 chanyiel01/lw-vh）
echo ==================================================

where git >nul 2>nul || (echo [错误] 没有安装 Git：https://git-scm.com/download/win & pause & exit /b 1)

rem ---------- 安全检查：config.json 等敏感文件必须被忽略 ----------
if not exist ".gitignore" (echo [错误] 缺少 .gitignore，为防止上传 config.json，已停止。 & pause & exit /b 1)

if not exist ".git" (
  echo [1/5] 初始化本地仓库
  git init -q
  git checkout -q -b %BR%
)
git config user.name  >nul 2>nul || git config user.name  "lewei-vh"
git config user.email >nul 2>nul || git config user.email "lewei-vh@local"

for %%F in (config.json lewei.json) do (
  git check-ignore -q %%F
  if errorlevel 1 (echo [错误] %%F 没有被 .gitignore 忽略，已停止。 & pause & exit /b 1)
  git rm -q --cached --ignore-unmatch %%F >nul 2>nul
)

rem ---------- 仓库不存在时：装了 GitHub CLI 就自动建私有仓库 ----------
git ls-remote "%REPO%" >nul 2>nul
if errorlevel 1 (
  where gh >nul 2>nul
  if errorlevel 1 (
    echo [提示] 远程仓库还不存在或没有权限。
    echo        请先在 https://github.com/new 新建仓库 lw-vh，选择 Private，不要勾选 README，再重新运行本脚本。
    pause & exit /b 1
  )
  echo [2/5] 用 GitHub CLI 新建私有仓库 chanyiel01/lw-vh
  gh repo create chanyiel01/lw-vh --private --description "lewei-vh 宠物线业务系统" || (pause & exit /b 1)
)

git remote get-url origin >nul 2>nul && git remote set-url origin "%REPO%" || git remote add origin "%REPO%"

echo [3/5] 提交改动
git add -A
git add --renormalize . >nul 2>nul
git diff --cached --name-only | findstr /i /r "config\.json$ lewei\.json$" >nul && (echo [错误] 检测到敏感文件进入提交，已停止。 & git reset -q & pause & exit /b 1)
git diff --cached --quiet
if errorlevel 1 (
  git commit -q -m "sync %date% %time%"
) else (
  echo        没有新改动
)

echo [4/5] 合并远程改动
git fetch -q origin 2>nul
git rev-parse -q --verify origin/%BR% >nul 2>nul && git pull -q --rebase origin %BR%

echo [5/5] 推送到 GitHub
git push -u origin %BR% || (echo [错误] 推送失败，请检查网络或 GitHub 登录。 & pause & exit /b 1)
echo.
echo OK：已同步到 %REPO%
pause
