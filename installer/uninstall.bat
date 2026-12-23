@echo off
rem Windows runs this to uninstall Better Outlast Presence. It is not a
rem program of its own, on purpose: antivirus software is wary of an .exe it
rem has never seen, while this only needs Windows and the Python that came
rem along, both signed by their makers.
title Better Outlast Presence
cd /d "%~dp0"
"python\python.exe" -B uninstall.py %* || exit /b 1

rem Python has ended: its files can go now.
for /l %%i in (1,1,10) do if exist python (
    rd /s /q python 2>nul
    if exist python timeout /t 1 /nobreak >nul 2>nul
)
rem And so can these two. All on one line, and "goto" to leave this file first,
rem since a file that is gone cannot be read any further. The folder stays if
rem your settings are still in it.
cd /d "%TEMP%" & (goto) 2>nul & del /q "%~dp0uninstall.py" "%~f0" & rd "%~dp0" 2>nul & exit 0
