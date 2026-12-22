@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Understudy environment not found. Activate or restore the existing .venv first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m understudy2 %*
if errorlevel 1 pause
