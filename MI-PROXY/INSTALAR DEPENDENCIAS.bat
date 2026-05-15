@echo off
title Instalar dependencias del proxy
cd /d "%~dp0"
echo Instalando Flask y dependencias...
where py >nul 2>&1
if %errorlevel%==0 (
    py -m pip install flask requests urllib3
) else (
    python -m pip install flask requests urllib3
)
echo.
echo Listo. Ahora puedes ejecutar INICIAR PROXY.bat
pause
