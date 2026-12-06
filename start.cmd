@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -q -r requirements.txt || (pause & exit /b 1)
set "OPEN_BROWSER=1"
.venv\Scripts\python.exe serve.py
pause
