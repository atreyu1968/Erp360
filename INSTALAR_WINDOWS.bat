@echo off
setlocal
cd /d "%~dp0"
set "DEST=%LOCALAPPDATA%\ERP360"
if not "%~1"=="" set "DEST=%~1"
py -3 deploy.py install --target "%DEST%"
if errorlevel 1 (
  echo Instalacion no completada. Revise el mensaje anterior.
  pause
  exit /b 1
)
echo Instalacion preparada en "%DEST%"
echo Para iniciar: py -3 "%DEST%\deploy.py" start --target "%DEST%"
pause
