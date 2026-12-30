@echo off
cd /d "%~dp0"
call venv\Scripts\activate
start "" http://localhost:8000
uvicorn api.main:app --app-dir backend --port 8000
pause
