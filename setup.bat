@echo off
setlocal
cd /d "%~dp0"
title Subtitle Tool setup

echo.
echo  Subtitle Tool setup
echo  ===================
echo.

rem ---- 1. Python ----
set "PY="
for %%v in (3.13 3.12 3.11 3.14) do if not defined PY py -%%v -c "import sys" >nul 2>nul && set "PY=py -%%v"
if defined PY goto have_python
python -c "import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,14) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY goto have_python
echo  Python 3.11 to 3.14 was not found. Install it with this command:
echo.
echo      winget install -e --id Python.Python.3.13
echo.
echo  Then close this window and run setup.bat again.
goto failed

:have_python
echo  [1/4] Preparing Python (%PY%)
if exist ".venv\Scripts\python.exe" goto have_venv
%PY% -m venv .venv
if errorlevel 1 goto failed
:have_venv
set "VPY=.venv\Scripts\python.exe"

rem ---- 2. Packages ----
echo  [2/4] Installing packages. This can take a few minutes.
"%VPY%" -m pip install --quiet --upgrade pip
set "REQ=requirements.txt"
where nvidia-smi >nul 2>nul
if errorlevel 1 goto install
echo.
echo  An NVIDIA graphics card was found. GPU support makes transcription much faster.
echo  It is an extra download of about 1.3 GB.
choice /c YN /m "  Install GPU support"
if errorlevel 2 goto install
set "REQ=requirements-gpu.txt"
:install
"%VPY%" -m pip install -r %REQ%
if errorlevel 1 goto failed
if not exist ".env" copy /y ".env.example" ".env" >nul

rem ---- 3. FFmpeg ----
echo  [3/4] Checking FFmpeg
"%VPY%" scripts\check_setup.py --ffmpeg-only
if not errorlevel 1 goto have_ffmpeg
where winget >nul 2>nul
if errorlevel 1 goto manual_ffmpeg
winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
"%VPY%" scripts\check_setup.py --ffmpeg-only
if not errorlevel 1 goto have_ffmpeg
:manual_ffmpeg
echo.
echo  FFmpeg could not be installed automatically. Follow "Install FFmpeg by hand" in README.md.
echo  After that, start the app with run.bat.
goto failed

:have_ffmpeg
echo  [4/4] Final check
"%VPY%" scripts\check_setup.py
echo.
echo  Setup is finished. Start the app with run.bat
echo.
pause
exit /b 0

:failed
echo.
echo  Setup did not finish. The message above says what to do.
echo.
pause
exit /b 1
