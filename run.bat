@echo off
cd /d "%~dp0"
title Subtitle Tool
if not exist ".venv\Scripts\python.exe" goto no_setup
".venv\Scripts\python.exe" run.py
if errorlevel 1 pause
exit /b

:no_setup
echo.
echo  Run setup.bat first.
echo.
pause
