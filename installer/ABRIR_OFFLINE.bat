@echo off
setlocal
set "DEST=%LOCALAPPDATA%\ERP360"
set "PYTHON="
if exist "%DEST%\runtime-path.txt" set /p PYTHON=<"%DEST%\runtime-path.txt"
if not defined PYTHON (
  echo No se encuentra el entorno privado de ERP360.
  pause
  exit /b 1
)
"%PYTHON%" "%DEST%\admin.py" --target "%DEST%"
if errorlevel 1 pause
