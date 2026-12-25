@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe -X utf8 watch.py --opponent mortal
if errorlevel 1 pause
