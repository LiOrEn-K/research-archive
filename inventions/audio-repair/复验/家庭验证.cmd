@echo off
setlocal
cd /d "%~dp0" || exit /b 1
where py >nul 2>nul
if errorlevel 1 goto alt
py -3 -X utf8 -B home.py
goto done
:alt
python -X utf8 -B home.py
:done
set "rc=%errorlevel%"
if not "%rc%"=="0" echo Check Python 3.10+ and the messages above.
pause
exit /b %rc%
