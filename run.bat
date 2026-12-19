@echo off
cd /d "%~dp0"
title Quote Harvester
if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  python -m venv .venv 2>nul || py -3 -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo Python was not found. Install Python 3.9+ from python.org and tick "Add Python to PATH".
  pause & exit /b 1
)
call ".venv\Scripts\activate.bat"
echo Installing requirements...
python -m pip install -q -r requirements.txt
python app.py
pause
