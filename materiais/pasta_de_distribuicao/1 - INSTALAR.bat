@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Instalacao - Plataforma de Analise Protegida
cd /d "%~dp0programa"

echo ================================================================
echo    INSTALACAO DA PLATAFORMA
echo    Precisa de internet SOMENTE agora. Leva de 5 a 15 minutos.
echo ================================================================
echo.

rem ------------------------------------------------------------ 1. Python
echo [1/4] Procurando o Python...
call :achar_python
if defined PY goto python_ok
echo       Python nao encontrado neste computador.
where winget >nul 2>&1
if errorlevel 1 goto python_manual
choice /c SN /m "      Instalar o Python 3.12 automaticamente agora"
if errorlevel 2 goto python_manual
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
call :achar_python
if defined PY goto python_ok
:python_manual
echo.
echo   Instale o Python 3.12 pelo site:  https://www.python.org/downloads/
echo   IMPORTANTE: na primeira tela do instalador marque "Add python.exe to PATH".
echo   Depois feche esta janela e de dois cliques em "1 - INSTALAR" novamente.
echo.
pause
exit /b 1
:python_ok
echo       OK - Python encontrado.
echo.

rem ------------------------------------------------------------ 2. Bibliotecas
echo [2/4] Instalando as bibliotecas da plataforma (alguns minutos)...
if exist ".venv\Scripts\python.exe" goto venv_ok
%PY% -m venv .venv
if errorlevel 1 goto erro_venv
:venv_ok
".venv\Scripts\python.exe" -m pip install --upgrade pip --disable-pip-version-check -q
".venv\Scripts\python.exe" -m pip install -r requirements.txt --disable-pip-version-check -q
if errorlevel 1 goto erro_pip
rem evita que o Streamlit pergunte o e-mail na primeira execucao
if not exist "%USERPROFILE%\.streamlit" mkdir "%USERPROFILE%\.streamlit"
if exist "%USERPROFILE%\.streamlit\credentials.toml" goto cred_ok
> "%USERPROFILE%\.streamlit\credentials.toml" echo [general]
>> "%USERPROFILE%\.streamlit\credentials.toml" echo email = ""
:cred_ok
echo       OK - bibliotecas instaladas.
echo.

rem ------------------------------------------------------------ 3. Ollama
echo [3/4] Procurando o Ollama (programa que roda a IA no seu computador)...
call :achar_ollama
if defined OLLAMA goto ollama_ok
echo       Ollama nao encontrado neste computador.
where winget >nul 2>&1
if errorlevel 1 goto ollama_manual
choice /c SN /m "      Instalar o Ollama automaticamente agora"
if errorlevel 2 goto ollama_manual
winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
call :achar_ollama
if defined OLLAMA goto ollama_ok
:ollama_manual
echo.
echo   Instale o Ollama pelo site:  https://ollama.com/download
echo   Depois feche esta janela e de dois cliques em "1 - INSTALAR" novamente.
echo.
pause
exit /b 1
:ollama_ok
%OLLAMA% list >nul 2>&1
if not errorlevel 1 goto ollama_rodando
start "" /min %OLLAMA% serve
timeout /t 6 /nobreak >nul
:ollama_rodando
echo       OK - Ollama encontrado.
echo.

rem ------------------------------------------------------------ 4. Modelo
echo [4/4] Baixando o modelo de IA qwen2.5-coder:3b (cerca de 2 GB)...
%OLLAMA% pull qwen2.5-coder:3b
if errorlevel 1 goto erro_modelo

echo.
echo ================================================================
echo    INSTALACAO CONCLUIDA!
echo    A partir de agora a plataforma funciona SEM internet.
echo    Para usar, de dois cliques em "2 - ABRIR PLATAFORMA".
echo ================================================================
echo.
pause
exit /b 0

rem ------------------------------------------------------------ erros
:erro_venv
echo.
echo   ERRO ao criar o ambiente do Python. Tente mover a pasta para
echo   C:\Plataforma-Publico (caminho curto, sem acentos) e instalar de novo.
pause
exit /b 1
:erro_pip
echo.
echo   ERRO ao baixar as bibliotecas. Confira a internet e rode de novo.
echo   Se estiver numa rede da faculdade com bloqueio, tente outra rede.
pause
exit /b 1
:erro_modelo
echo.
echo   ERRO ao baixar o modelo. Confira a internet e rode de novo
echo   (o download continua de onde parou).
pause
exit /b 1

rem ------------------------------------------------------------ funcoes
:achar_python
set "PY="
for %%V in (3.13 3.12 3.11 3.10) do (
  if not defined PY py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
)
if defined PY exit /b 0
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1 && set "PY=python"
if defined PY exit /b 0
for %%N in (313 312 311 310) do (
  if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python%%N\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python%%N\python.exe"
)
exit /b 0

:achar_ollama
set "OLLAMA="
where ollama >nul 2>&1 && set "OLLAMA=ollama"
if defined OLLAMA exit /b 0
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set OLLAMA="%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
exit /b 0
