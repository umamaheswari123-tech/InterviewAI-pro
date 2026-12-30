@echo off
cd /d "%~dp0"
call venv\Scripts\activate
echo Open  http://localhost:8501  in the browser ^(do NOT use the Network URL with numbers: camera and mic are blocked there^)
streamlit run frontend\streamlit\app.py --server.address localhost
pause
