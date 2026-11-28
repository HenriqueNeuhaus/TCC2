@echo off
chcp 65001 >nul
REM Instalação (precisa de internet SOMENTE nesta etapa)
cd /d "%~dp0"
echo [1/3] Criando ambiente virtual Python (.venv)...
python -m venv .venv || (echo ERRO: Python nao encontrado. Instale o Python 3.11+ em python.org & pause & exit /b 1)
echo [2/3] Instalando bibliotecas...
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt || (echo ERRO ao instalar bibliotecas & pause & exit /b 1)
echo [3/3] Baixando o modelo de linguagem local (pode demorar)...
ollama pull qwen2.5-coder:3b || echo AVISO: Ollama nao encontrado. Instale em ollama.com e rode: ollama pull qwen2.5-coder:3b
echo.
echo Instalacao concluida. A partir de agora a plataforma funciona sem internet.
echo Para abrir, de dois cliques em iniciar.bat
pause
