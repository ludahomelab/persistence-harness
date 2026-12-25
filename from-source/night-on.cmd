@echo off
rem Turns night mode on. It also starts at every sign-in, with no window.
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo Run get-python.cmd first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -B from-source\night.py on
if errorlevel 1 (
    pause
    exit /b 1
)
echo This window closes by itself in 10 seconds.
"%SystemRoot%\System32\timeout.exe" /t 10 >nul
