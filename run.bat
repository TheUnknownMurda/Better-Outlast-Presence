@echo off
rem Runs Better Outlast Presence from its source. Options go through, for
rem example: run.bat --doctor
title Better Outlast Presence
cd /d "%~dp0"

set "PYTHON=python"
where python >nul 2>nul || set "PYTHON=py -3"
%PYTHON% -c "import sys; sys.exit(sys.version_info < (3, 9))" 2>nul || goto :nopython

%PYTHON% main.py %*
if errorlevel 1 pause
exit /b

:nopython
echo Python 3.9 or later is needed: https://www.python.org/downloads/
echo The installer of Better Outlast Presence brings its own and needs nothing:
echo https://github.com/TheUnknownMurda/Better-Outlast-Presence/releases/latest
pause
exit /b 1
