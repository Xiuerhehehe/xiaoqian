@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
chcp 65001 >nul
set "PY=python"
if exist "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" set "PY=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=%CD%\.venv\Scripts\python.exe"
"%PY%" -B -X utf8 launch.py restart
if errorlevel 1 (
 if not defined XQ_BATCH_TEST pause
 exit /b 1
)
if not defined XQ_BATCH_TEST start "" "http://127.0.0.1:19940/"
exit /b 0
