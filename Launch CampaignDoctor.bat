@echo off
cd /d "%~dp0"
py -3.12 -m venv .desktop-venv
if errorlevel 1 goto fail
".desktop-venv\Scripts\python.exe" -m pip install -r requirements-desktop.txt
if errorlevel 1 goto fail
start "" ".desktop-venv\Scripts\pythonw.exe" "%~dp0desktop_launcher.py"
exit /b 0
:fail
echo Setup failed. Install Python 3.12 and retry.
pause
exit /b 1
