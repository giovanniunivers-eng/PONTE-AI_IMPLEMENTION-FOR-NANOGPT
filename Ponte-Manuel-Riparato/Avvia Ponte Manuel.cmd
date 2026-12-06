@echo off
setlocal
set "PONTE_PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%~dp0Ponte-Manuel.ps1" (
    echo Interfaccia Ponte-Manuel.ps1 mancante.
    pause
    exit /b 1
)
start "" "%PONTE_PS%" -NoLogo -NoProfile -STA -ExecutionPolicy Bypass -NoExit -File "%~dp0Ponte-Manuel.ps1"
exit /b 0
