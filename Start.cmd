@echo off
cd /d "%~dp0"
set "py=python"
if exist "..\..\.venv\Scripts\python.exe" set "py=..\..\.venv\Scripts\python.exe"
if exist "..\.venv\Scripts\python.exe" set "py=..\.venv\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "py=.venv\Scripts\python.exe"
if exist "runtime\Scripts\python.exe" set "py=runtime\Scripts\python.exe"
"%py%" -c "import numpy, PIL, onnxruntime, tkinter" 2>nul
if not errorlevel 1 goto run
echo Creating a separate Python environment for Backstage...
if exist "runtime\Scripts\python.exe" goto install
python -m venv runtime
if errorlevel 1 goto end
:install
set "py=runtime\Scripts\python.exe"
"%py%" -m pip install pillow numpy onnxruntime
if errorlevel 1 goto end
:run
"%py%" depth.py
:end
pause
