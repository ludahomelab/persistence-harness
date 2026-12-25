@echo off
rem Stops every run (it is saved), its computer and the program. Frees the graphics card.
cd /d "%~dp0.."
".venv\Scripts\python.exe" -B from-source\harness_window.py stop
pause
