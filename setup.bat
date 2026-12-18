@echo off
rem Prometheus setup from any shell, with the options of setup.ps1: setup.bat [-Check [-Json]] [-Zip file] [-FromSource [-WhatIf] [-Yes]]
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
exit /b %errorlevel%
