@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Sanyam Launcher

echo.
echo ============================================
echo   Sanyam - starting
echo ============================================
echo.

if not exist ".venv\Scripts\python.exe" (
  echo Dependencies are missing. Running setup first...
  call "%~dp0setup.bat" --no-pause
  if errorlevel 1 exit /b 1
)

if not exist ".env" copy ".env.example" ".env" >nul
if not exist "logs" mkdir "logs"
if not exist "data" mkdir "data"

REM Load optional .env values (KEY=value lines; # comments are skipped).
for /f "usebackq tokens=1,* delims==" %%A in (".env") do (
  if not "%%A"=="" if not "%%A:~0,1"=="#" set "%%A=%%B"
)

if not defined NIFTY_SIM set "NIFTY_SIM=0"
if not defined BACKEND_PORT set "BACKEND_PORT=8010"
if not defined FRONTEND_PORT set "FRONTEND_PORT=3010"
if not defined API_PROXY set "API_PROXY=http://127.0.0.1:%BACKEND_PORT%"
if not defined PORT set "PORT=%FRONTEND_PORT%"

echo Backend  : http://127.0.0.1:%BACKEND_PORT%  (NIFTY_SIM=%NIFTY_SIM%)
echo Frontend : http://127.0.0.1:%FRONTEND_PORT%
echo Logs     : %~dp0logs
echo.

start "Sanyam API" "%~dp0scripts\start_backend.bat"
if exist "frontend\.next\BUILD_ID" (
  start "Sanyam UI" "%~dp0scripts\start_frontend_prod.bat"
) else (
  start "Sanyam UI" "%~dp0scripts\start_frontend_dev.bat"
)

echo Waiting for Sanyam to become ready...
timeout /t 10 /nobreak >nul
start "" "http://127.0.0.1:%FRONTEND_PORT%"

echo.
echo Sanyam is running in the API and UI windows.
echo Close those windows to stop the servers.
echo.
timeout /t 3 /nobreak >nul
endlocal
