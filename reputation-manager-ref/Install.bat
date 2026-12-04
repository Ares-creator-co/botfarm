@echo off
title Monster - one time setup
cd /d "%~dp0"
set AUTO=%~1
echo.
echo  Monster - setting up on this PC
echo  -------------------------------------------
echo.
echo  This installs the small local runtime and builds the app.
echo  It only runs once. Nothing is uploaded anywhere.
echo.

where node >nul 2>nul
if errorlevel 1 (
  echo  Node.js was not found.
  echo  Install the LTS build from https://nodejs.org then run this file again.
  echo.
  pause
  exit /b 1
)

call npm install
if errorlevel 1 goto failed

call npm run build
if errorlevel 1 goto failed

echo.
echo  Creating the desktop shortcut...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\create-shortcut.ps1" %AUTO%
if errorlevel 1 goto failed

echo.
echo  Setup finished. Double-click "Monster" on your desktop to start.
echo.
if /i not "%AUTO%"=="/auto" pause
exit /b 0

:failed
echo.
echo  Setup failed - the messages above show why.
echo.
if /i not "%AUTO%"=="/auto" pause
exit /b 1
