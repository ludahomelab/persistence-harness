@echo off
rem Starts the program if needed and opens its page in a window of its own.
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo Run get-python.cmd first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -B from-source\harness_window.py open
pause
