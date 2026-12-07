@echo off
rem Double-click to start the RUPP-SPKB Telegram bot on the TEST data.
rem - Qdrant already running: the bot starts right away.
rem - Qdrant not running (e.g. after a PC restart): opens Docker Desktop, waits
rem   for it (max 2 minutes), starts the Qdrant container, then starts the bot.
rem Keep this window open: closing it (or Ctrl+C) stops the bot.
rem Add --check (from a terminal) to test everything without contacting Telegram.
setlocal
title RUPP Telegram bot
cd /d "%~dp0"
set "PYTHON=%~dp0.venv\Scripts\python.exe"
set "DOCKER_DESKTOP=%ProgramFiles%\Docker\Docker\Docker Desktop.exe"

if not exist "%PYTHON%" goto no_python

rem --- 1. Qdrant already running? Then start the bot right away.
curl.exe -s -o nul -m 3 http://localhost:6333/
if not errorlevel 1 goto qdrant_ready

rem --- 2. Docker: open Docker Desktop if it is not running, then wait (max 2 min).
docker info >nul 2>&1
if not errorlevel 1 goto docker_ready
if not exist "%DOCKER_DESKTOP%" goto no_docker_desktop
echo Opening Docker Desktop...
start "" "%DOCKER_DESKTOP%"
set /a TRIES=0
:wait_docker
rem ping works as a 3-second pause, even when there is no keyboard input.
ping -n 4 127.0.0.1 >nul
docker info >nul 2>&1
if not errorlevel 1 goto docker_ready
set /a TRIES+=1
echo Waiting for Docker... (%TRIES%)
if %TRIES% lss 40 goto wait_docker
echo Docker did not get ready within 2 minutes.
echo Open Docker Desktop, wait until it is running, then double-click this file again.
goto fail
:docker_ready

rem --- 3. Start the Qdrant container, then wait until it answers (max 1 min).
echo Starting Qdrant...
docker compose up -d qdrant
set /a TRIES=0
:wait_qdrant
ping -n 3 127.0.0.1 >nul
curl.exe -s -o nul -m 3 http://localhost:6333/
if not errorlevel 1 goto qdrant_ready
set /a TRIES+=1
if %TRIES% lss 30 goto wait_qdrant
echo Qdrant did not start. Check Docker Desktop, Containers.
goto fail
:qdrant_ready

rem --- 4. Ollama (Gemma) is optional: without it the bot shows document passages.
curl.exe -s -o nul -m 3 http://127.0.0.1:11434/
if not errorlevel 1 goto start_bot
echo Warning: Ollama is not running, so Gemma answers are off.
echo The bot still starts and shows the document passages instead.
echo.

:start_bot
echo Starting the bot. It is ready when you see "Application started" (about 45 s).
echo Close this window or press Ctrl+C to stop it.
echo.
"%PYTHON%" scripts\run_bot_test.py %*
set "BOT_EXIT=%ERRORLEVEL%"
if not "%BOT_EXIT%"=="0" pause
exit /b %BOT_EXIT%

:no_python
echo The project's Python environment .venv is missing. See README.md for setup.
goto fail

:no_docker_desktop
echo Docker Desktop is not installed at "%DOCKER_DESKTOP%".
goto fail

:fail
pause
exit /b 1
