@echo off
setlocal
cd /d "%~dp0"
set "DEST=%~dp0"
if not "%~1"=="" set "DEST=%~1"
py -3 "%DEST%\admin.py" --target "%DEST%"
if errorlevel 1 pause
