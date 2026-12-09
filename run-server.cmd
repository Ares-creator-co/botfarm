@echo off
cd /d C:\botfarm
set LOGDIR=C:\botfarm\data\logs
if not exist "%LOGDIR%" mkdir "%LOGDIR%"
:loop
C:\botfarm\venv\Scripts\python.exe -m uvicorn server:app --host 0.0.0.0 --port 8000 >> "%LOGDIR%\server.log" 2>&1
timeout /t 10 /nobreak >nul
goto loop
