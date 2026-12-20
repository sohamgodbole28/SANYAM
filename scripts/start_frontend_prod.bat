@echo off
cd /d "%~dp0..\frontend"
if not defined API_PROXY set "API_PROXY=http://127.0.0.1:8011"
if not defined PORT set "PORT=3011"
title Sanyam UI
call npm run start
