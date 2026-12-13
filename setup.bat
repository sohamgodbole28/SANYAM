@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Sanyam Setup

echo.
echo ============================================
echo   Sanyam - one-click setup (Windows)
echo ============================================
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
    pause
    exit /b 1
  )
  set "PY=python"
)

%PY% -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
  echo ERROR: Python 3.10 or newer is required.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating Python virtual environment...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo ERROR: Could not create .venv.
    pause
    exit /b 1
  )
)

echo Installing Python dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :failed
".venv\Scripts\pip.exe" install -r requirements.txt
if errorlevel 1 goto :failed

REM ---------------------------------------------------------------------------
REM Node / Next.js
REM ---------------------------------------------------------------------------
where node >nul 2>nul
if errorlevel 1 (
  echo ERROR: Node.js 20+ was not found.
  echo Install it from https://nodejs.org/ and run this again.
  pause
  exit /b 1
)

node -e "const v=process.versions.node.split('.').map(Number); process.exit(v[0]>=20?0:1)"
if errorlevel 1 (
  echo ERROR: Node.js 20 or newer is required.
  node -v
  pause
  exit /b 1
)

echo Installing frontend dependencies...
pushd frontend
call npm install --no-audit --no-fund
if errorlevel 1 goto :failed_pop
echo Building the frontend...
call npm run build
if errorlevel 1 goto :failed_pop
popd

REM ---------------------------------------------------------------------------
REM Local configuration
REM ---------------------------------------------------------------------------
if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo Created .env from .env.example.
)
if not exist "data" mkdir "data"
if not exist "logs" mkdir "logs"

echo.
echo ============================================
echo   Setup complete
echo ============================================
echo.
echo Start Sanyam by double-clicking: run.bat
echo.
echo Live Upstox data is used by default (NIFTY_SIM=0).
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
pause
exit /b 1
