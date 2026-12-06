@echo off
rem Collect + build dashboard only (NO telegram), then open dashboard
call "%~dp0run_clipping.bat" --no-send --open
pause
