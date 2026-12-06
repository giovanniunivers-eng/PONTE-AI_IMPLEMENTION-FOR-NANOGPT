@echo off
powershell.exe -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Ripristina.ps1" -Ripara
exit /b %errorlevel%
