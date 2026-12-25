@echo off
rem Makes the program's own Python in ..\.venv, as the installer would carry it:
rem python.org's embeddable Python and the locked packages, each checked by its SHA-256.
setlocal
cd /d "%~dp0.."
if exist ".venv\Scripts\python.exe" (
    echo Already there: %CD%\.venv
    echo This window closes by itself in 10 seconds.
    "%SystemRoot%\System32\timeout.exe" /t 10 >nul
    exit /b 0
)
py -3 app\release\runtime.py . "%LOCALAPPDATA%\persistence-downloads"
if errorlevel 1 (
    echo.
    echo That did not work. Copy the last lines above and paste them to Claude.
    pause
    exit /b 1
)
echo.
echo Done. Now open.cmd
echo This window closes by itself in 10 seconds.
"%SystemRoot%\System32\timeout.exe" /t 10 >nul
