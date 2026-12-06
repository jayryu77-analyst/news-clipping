@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo  News Clipping v2 - setup
echo ============================================
where py >nul 2>&1
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")
echo [1/2] Installing python package (requests)...
%PY% -m pip install -q -r requirements.txt
echo [2/2] Registering daily 06:00 task in Windows Task Scheduler...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_schedule.ps1"
echo.
echo Done. Next: run 2_preview.bat to check the dashboard.
pause
