@echo off
cd /d "%~dp0"
if not exist venv\.ready (
  call setup.bat
  if errorlevel 1 exit /b 1
  echo ok> venv\.ready
)
call run_web.bat
