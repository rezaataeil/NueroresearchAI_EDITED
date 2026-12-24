@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul || (echo Python launcher not found. Install Python 3.11 x64 first.& pause & exit /b 1)
py -3.11 -m venv .venv
if errorlevel 1 goto failed
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
if errorlevel 1 goto failed
pip install -r requirements.txt pyinstaller
if errorlevel 1 goto failed
pyinstaller --noconfirm --clean --onefile --windowed --name NeuroResearchAI --icon assets\app_icon.ico --add-data "assets;assets" --collect-all PySide6 --collect-all shiboken6 --hidden-import neuroresearch.licensing main.py
if errorlevel 1 goto failed
echo.
echo Build complete: dist\NeuroResearchAI.exe
echo Copy .env.example to .env beside the EXE and add your own AI settings if needed.
pause
exit /b 0
:failed
echo.
echo Build failed. Read the error above.
pause
exit /b 1
