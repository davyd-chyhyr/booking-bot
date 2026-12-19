@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv (
    echo Створюю середовище й ставлю залежності, це один раз...
    py -m venv .venv || goto :error
    .venv\Scripts\python -m pip install -r requirements.txt || goto :error
)
if not exist .env (
    copy .env.example .env >nul
    echo Створено файл .env. Впишіть у нього BOT_TOKEN і ADMIN_ID, збережіть і запустіть знову.
    notepad .env
    exit /b 0
)
.venv\Scripts\python main.py
pause
exit /b 0
:error
echo Не вдалося підготувати середовище. Перевірте, що встановлено Python (py).
pause
exit /b 1
