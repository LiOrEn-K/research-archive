@echo off
setlocal
cd /d "%~dp0"
set "PYTHONDONTWRITEBYTECODE=1"
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if exist "%PY%" (
  "%PY%" -B replay.py %*
) else (
  py -3 -B replay.py %*
)
if errorlevel 1 echo FAILED - see the error above.
pause
endlocal