@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "ERP_DB="
"%~dp0releases\portable\.runtime\python.exe" -E -s "%~dp0admin.py" --target "%~dp0."
if errorlevel 1 pause
