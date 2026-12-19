@echo off
rem ============================================================
rem  Run the test suite in the project's virtual environment.
rem  If the environment does not exist yet, run start.bat first.
rem ============================================================
setlocal
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment venv is missing. Run start.bat once first.
    pause
    exit /b 1
)
"venv\Scripts\python.exe" -m pytest
set "EXIT=%ERRORLEVEL%"
echo.
if not "%EXIT%"=="0" echo Tests failed. See the output above.
pause
endlocal & exit /b %EXIT%
