@echo off
rem Starts the program if needed and opens its page in a window of its own.
rem This one closes at once then. It stays when there was an error.
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo Run get-python.cmd first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -B from-source\harness_window.py open
if errorlevel 1 (
    pause
    exit /b 1
)
