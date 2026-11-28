@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 goto :error
)
".venv\Scripts\python.exe" -m pip show PySide6-Addons Pillow vosk >nul 2>nul
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto :error
)
".venv\Scripts\python.exe" run_seven.py
if errorlevel 1 goto :error
exit /b 0
:error
echo No se pudo iniciar Seven. Verifica Python 3.12 y revisa el mensaje anterior.
pause
exit /b 1
