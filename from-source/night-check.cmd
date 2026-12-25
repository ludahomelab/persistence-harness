@echo off
rem Shows what night mode sees right now. Starts and stops nothing.
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo Run get-python.cmd first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -B from-source\night.py check
pause
