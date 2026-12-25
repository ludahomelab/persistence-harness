@echo off
rem Stops every run (it is saved), its computer and the program. Frees the graphics card.
rem The window closes by itself after 10 seconds. It stays when something could not be stopped.
cd /d "%~dp0.."
".venv\Scripts\python.exe" -B from-source\harness_window.py stop
if errorlevel 1 (
    pause
    exit /b 1
)
echo This window closes by itself in 10 seconds.
"%SystemRoot%\System32\timeout.exe" /t 10 >nul
