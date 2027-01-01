@echo off
cd /d "%~dp0"
if exist "%~dp0.venv\Scripts\pythonw.exe" (
    start "" "%~dp0.venv\Scripts\pythonw.exe" -m understudy2.greenroom.lounge --root "%~dp0.."
) else (
    python -m understudy2.greenroom.lounge --root "%~dp0.."
)
