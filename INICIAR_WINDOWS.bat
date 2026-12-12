@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || goto error
)
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto error
echo Abra http://127.0.0.1:8000 en el navegador.
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
if errorlevel 1 goto error
exit /b 0
:error
echo Error de instalacion o arranque. Compruebe Python y el puerto 8000.
pause
exit /b 1
