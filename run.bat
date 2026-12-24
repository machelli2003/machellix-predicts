@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating the Python environment...
  python -m venv .venv
  if errorlevel 1 goto failed
)
echo Checking packages...
".venv\Scripts\python.exe" -m pip install -q -r backend\requirements.txt
if errorlevel 1 goto failed
echo Starting. Leave this window open, then go to http://localhost:5000
".venv\Scripts\python.exe" backend\main.py
:failed
pause
