@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Plataforma de Analise Protegida - NAO FECHE esta janela
cd /d "%~dp0programa"

if exist ".venv\Scripts\python.exe" goto instalado
echo.
echo   A plataforma ainda nao foi instalada.
echo   De dois cliques em "1 - INSTALAR" primeiro.
echo.
pause
exit /b 1
:instalado

rem liga o Ollama, se ainda nao estiver rodando
set "OLLAMA="
where ollama >nul 2>&1 && set "OLLAMA=ollama"
if not defined OLLAMA if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set OLLAMA="%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if not defined OLLAMA goto abrir
%OLLAMA% list >nul 2>&1
if not errorlevel 1 goto abrir
echo Ligando o Ollama...
start "" /min %OLLAMA% serve
timeout /t 6 /nobreak >nul

:abrir
rem respostas do questionario ficam ao lado deste arquivo
set "PASTA_FEEDBACK=%~dp0respostas_questionario"
echo.
echo ================================================================
echo    A plataforma vai abrir no navegador em alguns segundos.
echo    Endereco: http://localhost:8501  (so funciona neste computador)
echo.
echo    NAO FECHE esta janela enquanto estiver usando.
echo    Para encerrar: feche o navegador e depois esta janela.
echo ================================================================
echo.
".venv\Scripts\python.exe" -m streamlit run app.py
pause
