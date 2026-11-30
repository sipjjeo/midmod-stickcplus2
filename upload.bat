@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

if "%GITHUB_TOKEN%"=="" (
  echo [ERROR] GITHUB_TOKEN is not set.
  echo.
  echo Set it first, for example:
  echo   set GITHUB_TOKEN=github_pat_xxxxxxxxxxxx
  echo   upload.bat
  echo.
  exit /b 1
)

echo Repository: https://github.com/sipjjeo/midmod-stickcplus2
echo Files to upload:
for /f %%A in ('git ls-files ^| find /c /v ""') do echo   %%A files
echo.

REM Use the token only for this push, then restore the clean URL so it is
REM never stored in .git/config.
git remote set-url origin https://sipjjeo:%GITHUB_TOKEN%@github.com/sipjjeo/midmod-stickcplus2.git
git push -u origin HEAD:main
set ERR=%ERRORLEVEL%
git remote set-url origin https://github.com/sipjjeo/midmod-stickcplus2.git

if %ERR%==0 (
  echo.
  echo [OK] Uploaded to https://github.com/sipjjeo/midmod-stickcplus2
) else (
  echo.
  echo [FAILED] push returned error %ERR%
)
exit /b %ERR%
