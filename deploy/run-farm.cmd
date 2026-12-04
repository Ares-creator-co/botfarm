@echo off
cd /d C:\botfarm
set LOGDIR=C:\botfarm\data\logs
if not exist "%LOGDIR%" mkdir "%LOGDIR%"
call C:\botfarm\venv\Scripts\activate.bat
:loop
python farm.py --serve >> "%LOGDIR%\farm.log" 2>&1
timeout /t 10 /nobreak >nul
goto loop
