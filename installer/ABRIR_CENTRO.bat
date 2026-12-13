@echo off
setlocal
set "DEST=%LOCALAPPDATA%\ERP360"
py -3.12 "%DEST%\admin.py" --target "%DEST%"
if errorlevel 1 pause
