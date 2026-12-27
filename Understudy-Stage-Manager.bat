@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Understudy's .venv is missing. Launch from the existing Understudy repository.
    pause
    exit /b 1
)
rem The persisted Stage Manager settings are shared; ignore stale session tokens.
set "STAGE_MANAGER_TOKEN="
".venv\Scripts\python.exe" "understudy_stage_manager.py" %*
if errorlevel 1 pause
