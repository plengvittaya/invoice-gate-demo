@echo off
REM Invoice gate demo: opens http://localhost:8501
cd /d "%~dp0"
pip install -q -r requirements.txt
set PP_ENGINES=%~dp0..\..\engines
streamlit run app.py
pause
