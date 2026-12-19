@echo off
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
    echo Creating virtual environment, one time only...
    py -m venv .venv
    if errorlevel 1 goto error
)

.venv\Scripts\python.exe -c "import aiogram, openpyxl, dotenv" >nul 2>&1
if errorlevel 1 (
    echo Installing dependencies, please wait a few minutes...
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    if errorlevel 1 goto error
)

if not exist .env (
    copy .env.example .env >nul
    echo File .env created. Fill in BOT_TOKEN and ADMIN_ID, save it and run start.bat again.
    notepad .env
    pause
    exit /b 0
)

.venv\Scripts\python.exe main.py
pause
exit /b 0

:error
echo Setup failed. Check that Python is installed (command: py) and the internet works.
pause
exit /b 1
