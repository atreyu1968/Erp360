@echo off
setlocal
cd /d "%~dp0"
py -3 "%~dp0server_task.py" --target "%~dp0."
exit /b %errorlevel%
