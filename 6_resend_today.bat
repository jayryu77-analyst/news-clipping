@echo off
rem Re-send today's clipping (no re-collect): image + text
call "%~dp0run_clipping.bat" --resend
pause
