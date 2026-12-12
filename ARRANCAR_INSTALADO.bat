@echo off
setlocal
set "DEST=%LOCALAPPDATA%\ERP360"
if not "%~1"=="" set "DEST=%~1"
py -3 "%DEST%\deploy.py" start --target "%DEST%"
if errorlevel 1 pause
