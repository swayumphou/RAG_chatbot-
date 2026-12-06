@echo off
rem Double-click to start the RUPP-SPKB Telegram bot on the TEST data.
rem Docker Desktop (Qdrant) and Ollama (Gemma) must be running first.
rem Keep this window open: closing it (or Ctrl+C) stops the bot.
rem Add --check (from a terminal) to test everything without contacting Telegram.
setlocal
title RUPP Telegram bot
cd /d "%~dp0"
set "PYTHON=%~dp0.venv\Scripts\python.exe"

if not exist "%PYTHON%" (
    echo The project's Python environment .venv is missing. See README.md for setup.
    pause
    exit /b 1
)

curl.exe -s -o nul -m 3 http://localhost:6333/
if errorlevel 1 (
    echo Qdrant is not running. Open Docker Desktop, wait until it is running,
    echo then double-click this file again.
    pause
    exit /b 1
)

curl.exe -s -o nul -m 3 http://127.0.0.1:11434/
if errorlevel 1 (
    echo Warning: Ollama is not running, so Gemma answers are off.
    echo The bot still starts and shows the document passages instead.
    echo.
)

echo Starting the bot. It is ready when you see "Application started" (about 45 s).
echo Close this window or press Ctrl+C to stop it.
echo.
"%PYTHON%" scripts\run_bot_test.py %*
set "BOT_EXIT=%ERRORLEVEL%"
if not "%BOT_EXIT%"=="0" pause
exit /b %BOT_EXIT%
