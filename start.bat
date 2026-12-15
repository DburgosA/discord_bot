@echo off
REM Arranca el bot creando el entorno virtual la primera vez.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual...
    python -m venv .venv || goto :error
    .venv\Scripts\python.exe -m pip install --upgrade pip
    .venv\Scripts\python.exe -m pip install -r requirements.txt || goto :error
)

if not exist ".env" (
    echo Falta el archivo .env
    echo Copia .env.example a .env y rellena DISCORD_TOKEN y AI_API_KEY.
    pause
    exit /b 1
)

.venv\Scripts\python.exe bot.py
pause
exit /b 0

:error
echo Ocurrio un error. Revisa que Python este instalado y en el PATH.
pause
exit /b 1
