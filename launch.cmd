@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import PySide6.QtWidgets, PIL" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto failed
)
cd ..
"desktop\.venv\Scripts\python.exe" -m desktop
if errorlevel 1 goto failed
exit /b 0
:failed
echo Understudy could not start. Review the message above.
pause
exit /b 1
