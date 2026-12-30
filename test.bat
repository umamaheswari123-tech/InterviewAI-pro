@echo off
cd /d "%~dp0"
call venv\Scripts\activate
python backend\tests\run_all.py > test_output.txt 2>&1
type test_output.txt
echo.
echo Full output is also saved in test_output.txt
pause
