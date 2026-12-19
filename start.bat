@echo off
rem ============================================================
rem  Schedule Bot ChelGU TF - one-click launcher
rem  (ASCII-only on purpose: safe on any Windows codepage)
rem ============================================================
setlocal
cd /d "%~dp0"
title Schedule Bot - ChelGU TF (aiogram)
chcp 65001 >nul

echo ============================================
echo   Schedule Bot ChelGU TF - starting
echo ============================================
echo.

rem --- 0. Configuration file .env must exist (token is never stored in code) ---
if not exist ".env" (
    echo [ERROR] File .env is missing in the project folder.
    echo         Copy .env.example to .env and fill in BOT_TOKEN and ADMIN_ID.
    echo         The token is issued by @BotFather in Telegram.
    echo.
    pause
    exit /b 1
)

rem --- 1. Locate Python 3.11+ -----------------------------------------
set "PYCMD="
py -3 -c "import sys; raise SystemExit(sys.version_info.major != 3 or sys.version_info.minor in range(11))" >nul 2>&1
if not errorlevel 1 set "PYCMD=py -3"
if not defined PYCMD (
    python -c "import sys; raise SystemExit(sys.version_info.major != 3 or sys.version_info.minor in range(11))" >nul 2>&1
    if not errorlevel 1 set "PYCMD=python"
)
if not defined PYCMD (
    echo [ERROR] Python 3.11 or newer is not installed or not in PATH.
    echo         Install it from https://www.python.org/downloads/
    echo         and enable "Add python.exe to PATH" during installation.
    echo.
    pause
    exit /b 1
)
echo [1/4] Found Python:
%PYCMD% --version
echo.

rem --- 2. Virtual environment ----------------------------------------
if not exist "venv\Scripts\python.exe" (
    echo [2/4] Creating virtual environment venv...
    %PYCMD% -m venv venv
    if errorlevel 1 (
        echo [ERROR] Failed to create the virtual environment.
        pause
        exit /b 1
    )
) else (
    echo [2/4] Virtual environment already exists.
)
set "VENV_PY=%~dp0venv\Scripts\python.exe"
echo.

rem --- 3. Dependencies -------------------------------------------------
rem The marker lives inside venv on purpose: if venv is deleted, the marker goes with it
rem and the dependencies are installed again.
if exist "venv\.deps_installed" (
    echo [3/4] Dependencies already installed.
) else (
    echo [3/4] Installing dependencies - internet required, first run only...
    "%VENV_PY%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] pip install failed. Check the internet connection and try again.
        pause
        exit /b 1
    )
    type nul > "venv\.deps_installed"
)
echo.

rem --- 4. Run ----------------------------------------------------------
echo [4/4] Starting bot in long polling mode. Press Ctrl+C to stop.
echo.
"%VENV_PY%" main.py
set "EXIT=%ERRORLEVEL%"
echo.
if not "%EXIT%"=="0" echo Bot stopped with error code %EXIT%. See the messages above and logs\bot.log
echo.
pause
rem The exit code of main.py is passed to the caller (useful for scripts and Task Scheduler)
endlocal & exit /b %EXIT%
