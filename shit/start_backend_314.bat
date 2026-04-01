@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv314" py -3.14 -m venv .venv314
call .venv314\Scripts\activate.bat
python -m pip install --upgrade pip setuptools wheel
python -m pip install -r requirements.txt
python app.py
pause
