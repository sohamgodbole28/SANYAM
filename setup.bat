@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Sanyam Experimental Setup

echo.
echo ==================================================
echo   Sanyam Experimental - one-click setup (Windows)
echo ==================================================
echo.

REM ---------------------------------------------------------------------------
REM Python
REM ---------------------------------------------------------------------------
where py >nul 2>nul
if %errorlevel%==0 (
  set "PY=py -3"
) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo ERROR: Python 3.10+ was not found.
    echo Install it from https://www.python.org/downloads/ and tick "Add Python to PATH".
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
  )
  set "PY=python"
)

%PY% -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
  echo ERROR: Python 3.10 or newer is required.
  if /I not "%~1"=="--no-pause" pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating Python virtual environment...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo ERROR: Could not create .venv.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
  )
)

echo Installing Python dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :failed

REM ---------------------------------------------------------------------------
REM Local configuration (created before frontend build so ports wire in)
REM ---------------------------------------------------------------------------
if not exist ".env" (
  copy /Y ".env.example" ".env" >nul
  echo Created .env from .env.example.
)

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

REM ---------------------------------------------------------------------------
REM Node / Next.js (checks PATH, local runtime, then downloads portable LTS)
REM ---------------------------------------------------------------------------
echo Checking Node.js...
set "NODE_BIN="
for /f "usebackq delims=" %%I in (`powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\ensure_node.ps1"`) do set "NODE_BIN=%%I"
if not defined NODE_BIN goto :node_failed
set "PATH=%NODE_BIN%;%PATH%"

node -e "const v=process.versions.node.split('.').map(Number); process.exit(v[0]>=20?0:1)"
if errorlevel 1 (
  echo ERROR: Node.js 20 or newer is required.
  node -v
  if /I not "%~1"=="--no-pause" pause
  exit /b 1
)
for /f "delims=" %%V in ('node -v') do echo Node %%V

echo Installing frontend dependencies...
pushd frontend
call npm install --no-audit --no-fund
if errorlevel 1 goto :failed_pop
echo Building the frontend ^(API proxy %API_PROXY%^)...
call npm run build
if errorlevel 1 goto :failed_pop
popd

if not exist "data" mkdir "data"
if not exist "logs" mkdir "logs"

echo.
echo ==================================================
echo   Setup complete
echo ==================================================
echo.
echo Start Sanyam Experimental by double-clicking: run.bat
echo Backend:  http://127.0.0.1:%BACKEND_PORT%
echo Frontend: http://127.0.0.1:%FRONTEND_PORT%
echo Live Upstox data is used by default ^(NIFTY_SIM=%NIFTY_SIM%^).
echo Regenerate the Upstox token after 3:30 AM IST on every trading day.
echo Optional keys/settings: edit .env or use Settings in the UI.
echo.
if /I "%~1"=="--no-pause" exit /b 0
pause
exit /b 0

:failed_pop
popd
:failed
echo.
echo Setup failed. Review the error above.
if /I not "%~1"=="--no-pause" pause
exit /b 1

:node_failed
echo.
echo ERROR: Node.js 20+ could not be prepared.
echo Install Node.js from https://nodejs.org/ or check your internet connection and run setup again.
if /I not "%~1"=="--no-pause" pause
exit /b 1
