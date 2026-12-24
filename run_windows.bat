@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul || (echo Python launcher not found. Install Python 3.11 x64 first.& pause & exit /b 1)
if not exist .venv\Scripts\python.exe (
  py -3.11 -m venv .venv
  if errorlevel 1 goto failed
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
if errorlevel 1 goto failed
pip install -r requirements.txt
if errorlevel 1 goto failed
if not exist .env copy .env.example .env
python main.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Setup or application launch failed. Read the error above.
pause
exit /b 1
