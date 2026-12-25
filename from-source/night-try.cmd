@echo off
rem Runs night mode in this window at any hour, to test it. Ctrl+C ends it.
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo Run get-python.cmd first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -B from-source\night.py try
pause
