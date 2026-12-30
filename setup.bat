@echo off
cd /d "%~dp0"
echo ===== InterviewAI Pro : one-time setup =====
set PYCMD=
py -3.11 --version >nul 2>nul
if not errorlevel 1 set PYCMD=py -3.11
if "%PYCMD%"=="" (
  py -3.12 --version >nul 2>nul
  if not errorlevel 1 set PYCMD=py -3.12
)
if "%PYCMD%"=="" (
  echo.
  echo Python 3.11 was not found. Install Python 3.11 from python.org ^(tick "Add python.exe to PATH"^) and run this file again.
  echo Do not use Python 3.14, scikit-learn does not support it yet.
  pause
  exit /b 1
)
if not exist venv (
  echo Creating virtual environment with %PYCMD% ...
  %PYCMD% -m venv venv
  if errorlevel 1 goto fail
)
call venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 goto fail
python -c "import cv2,sys; sys.exit(0 if hasattr(cv2,'CascadeClassifier') else 1)"
if errorlevel 1 (
  echo.
  echo Wrong OpenCV build found. Fixing...
  pip uninstall -y opencv-python opencv-contrib-python opencv-python-headless
  pip install "opencv-python-headless<5"
)
echo.
echo Setup finished. Next: double-click test.bat, then run_streamlit.bat or run_web.bat
pause
exit /b 0
:fail
echo.
echo Something failed above. Copy the red error text and send it, do not close without reading it.
pause
exit /b 1
