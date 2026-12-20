@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Sanyam Experimental Launcher

echo.
echo ==================================================
echo   Sanyam Experimental - starting
echo ==================================================
echo.

if not exist ".venv\Scripts\python.exe" goto :run_setup
if not exist "frontend\node_modules" goto :run_setup
if not exist "frontend\.next\BUILD_ID" goto :run_setup
goto :after_setup

:run_setup
echo Dependencies/build missing - running one-click setup first...
call "%~dp0setup.bat" --no-pause
if errorlevel 1 exit /b 1

:after_setup
if not exist ".env" copy /Y ".env.example" ".env" >nul

for /f "usebackq tokens=1,* delims==" %%A in (".env") do (
  if not "%%A"=="" if not "%%A:~0,1"=="#" set "%%A=%%B"
)
if not defined BACKEND_PORT set "BACKEND_PORT=8011"
if not defined FRONTEND_PORT set "FRONTEND_PORT=3011"
if not defined NIFTY_SIM set "NIFTY_SIM=0"
if not defined API_PROXY set "API_PROXY=http://127.0.0.1:%BACKEND_PORT%"
if not defined NEXT_PUBLIC_API_BASE set "NEXT_PUBLIC_API_BASE=%API_PROXY%"
if not defined PORT set "PORT=%FRONTEND_PORT%"
if not defined UPSTOX_REDIRECT_URI set "UPSTOX_REDIRECT_URI=http://localhost:%BACKEND_PORT%/api/broker/upstox/callback"
set "NIFTY_SIM=%NIFTY_SIM%"

set "NODE_BIN="
for /f "usebackq delims=" %%I in (`powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\ensure_node.ps1"`) do set "NODE_BIN=%%I"
if not defined NODE_BIN (
  echo ERROR: Node.js 20+ could not be prepared. Run setup.bat and review the error.
  pause
  exit /b 1
)
set "PATH=%NODE_BIN%;%PATH%"

if not exist "logs" mkdir "logs"
if not exist "data" mkdir "data"

REM Stop stale listeners on this instance's ports so restart/update is deterministic.
powershell -NoProfile -ExecutionPolicy Bypass -Command "foreach($p in @(%BACKEND_PORT%,%FRONTEND_PORT%)){ try { Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue } } catch {} }"
ping -n 2 127.0.0.1 >nul

echo Backend  : http://127.0.0.1:%BACKEND_PORT%  ^(NIFTY_SIM=%NIFTY_SIM%^)
echo Frontend : http://127.0.0.1:%FRONTEND_PORT%
echo Logs     : %~dp0logs
echo.

start "Sanyam API" "%~dp0scripts\start_backend.bat"
if exist "frontend\.next\BUILD_ID" (
  start "Sanyam UI" "%~dp0scripts\start_frontend_prod.bat"
) else (
  start "Sanyam UI" "%~dp0scripts\start_frontend_dev.bat"
)

echo Waiting for Sanyam Experimental to become ready...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$u='http://127.0.0.1:%BACKEND_PORT%/api/health'; for($i=0;$i -lt 60;$i++){ try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 $u | Out-Null; exit 0 } catch { Start-Sleep -Seconds 1 } }; exit 1"
if errorlevel 1 echo WARNING: API is not responding yet - check the Sanyam API window.
if not defined SANYAM_NO_BROWSER start "" "http://127.0.0.1:%FRONTEND_PORT%"

echo.
echo Sanyam Experimental is running in the API and UI windows.
echo Close those windows to stop the servers.
echo.
if /I not "%SANYAM_NO_BROWSER%"=="1" timeout /t 3 /nobreak >nul
endlocal
