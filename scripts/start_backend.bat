@echo off
cd /d "%~dp0.."
if not defined NIFTY_SIM set "NIFTY_SIM=0"
if not defined BACKEND_PORT set "BACKEND_PORT=8011"
if not exist "logs" mkdir "logs"
title Sanyam API
".venv\Scripts\python.exe" -m uvicorn backend.app:app --host 127.0.0.1 --port %BACKEND_PORT%
