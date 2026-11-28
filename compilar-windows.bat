@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt "PyInstaller>=6.12,<7"
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --windowed --name Seven707 --collect-all vosk --add-data "assets/animations:assets/animations" --add-data "assets/vosk-model-small-es-0.42:assets/vosk-model-small-es-0.42" run_seven.py
exit /b %errorlevel%
