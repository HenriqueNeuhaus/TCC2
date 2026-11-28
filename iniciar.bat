@echo off
chcp 65001 >nul
cd /d "%~dp0"
REM Abre a plataforma em http://localhost:8501 (somente nesta maquina)
.venv\Scripts\python -m streamlit run app.py
pause
