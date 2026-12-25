@echo off
rem Runs night mode in this window at any hour, to test it. Ctrl+C ends it.
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo Run get-python.cmd first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -B from-source\night.py try
if errorlevel 1 (
    pause
    exit /b 1
)
echo This window closes by itself in 10 seconds.
"%SystemRoot%\System32\timeout.exe" /t 10 >nul
