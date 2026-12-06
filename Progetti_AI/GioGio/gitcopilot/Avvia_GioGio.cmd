@echo off
setlocal EnableExtensions DisableDelayedExpansion
title GioGio - Copilot e MCP locali
echo GioGio MCP - avvio v2 senza WinGet
if not exist "%~dp0Avvia.ps1" (
  echo Estrai tutto lo ZIP aggiornato in una cartella e avvia nuovamente questo file.
  pause
  exit /b 1
)
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Avvia.ps1"
if not "%ERRORLEVEL%"=="0" (
  pause
  exit /b 1
)
exit /b 0
