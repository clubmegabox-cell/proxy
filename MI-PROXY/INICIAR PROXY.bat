@echo off
title Mi Proxy - Video Stream Proxy
color 0A
cd /d "%~dp0"
echo.
echo  =====================================================
echo   MI PROXY - Reverse Proxy para Video Streams
echo  =====================================================
echo.
echo  Instalando dependencias...
where py >nul 2>&1
if %errorlevel%==0 (
    py -m pip install -r requirements.txt -q
) else (
    python -m pip install -r requirements.txt -q
)
echo.
echo  Iniciando proxy en http://localhost:8080/proxy?url=
echo  Presiona Ctrl+C para detener
echo.
where py >nul 2>&1
if %errorlevel%==0 (
    py app.py
) else (
    python app.py
)
pause
