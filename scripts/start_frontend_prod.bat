@echo off
cd /d "%~dp0..\frontend"
if not defined API_PROXY set "API_PROXY=http://127.0.0.1:8010"
if not defined PORT set "PORT=3010"
title Sanyam UI
call npm run start
