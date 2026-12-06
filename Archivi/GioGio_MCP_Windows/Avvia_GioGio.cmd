@echo off
setlocal EnableExtensions DisableDelayedExpansion
title GioGio - Copilot e MCP locali
set "PROJECT=D:\Progetti_AI\GioGio"
set "KIT=%~dp0"
set "RUNTIME=%LOCALAPPDATA%\GioGio-MCP\v1"
set "PATH=%ProgramFiles%\PowerShell\7;%ProgramFiles%\nodejs;%LOCALAPPDATA%\Microsoft\WinGet\Links;%APPDATA%\npm;%PATH%"

if not exist "%PROJECT%\." (
  echo Cartella di progetto non trovata: "%PROJECT%"
  goto failed
)

where pwsh.exe >nul 2>&1
if errorlevel 1 (
  call :install Microsoft.PowerShell
  if errorlevel 1 goto failed
)
node -e "process.exit(Number(process.versions.node.split('.')[0]) >= 22 ? 0 : 1)" >nul 2>&1
if errorlevel 1 (
  call :install OpenJS.NodeJS.LTS
  if errorlevel 1 goto failed
)
where copilot >nul 2>&1
if errorlevel 1 (
  call :install GitHub.Copilot
  if errorlevel 1 goto failed
)
where pwsh.exe >nul 2>&1 || goto pathIssue
where npm.cmd >nul 2>&1 || goto pathIssue
where copilot >nul 2>&1 || goto pathIssue
call copilot --help 2>nul | findstr /L /C:"--additional-mcp-config" >nul
if errorlevel 1 (
  echo GitHub Copilot CLI non supporta la configurazione MCP. Esegui winget upgrade --id GitHub.Copilot e riapri questo file.
  goto failed
)
node -e "process.exit(Number(process.versions.node.split('.')[0]) >= 22 ? 0 : 1)" || goto pathIssue

if not exist "%RUNTIME%\." mkdir "%RUNTIME%"
if not exist "%RUNTIME%\." goto failed
copy /y "%KIT%package.json" "%RUNTIME%\package.json" >nul || goto failed
copy /y "%KIT%package-lock.json" "%RUNTIME%\package-lock.json" >nul || goto failed
pushd "%RUNTIME%" || goto failed
call npm.cmd install --prefer-offline --no-audit --no-fund
if errorlevel 1 (
  popd
  goto failed
)
popd
pushd "%PROJECT%" || goto failed
node "%KIT%verifica.cjs" "%RUNTIME%" "%PROJECT%"
if errorlevel 1 (
  popd
  goto failed
)
echo.
echo Per controllare questa sessione dal browser, digita /remote on in Copilot.
echo Apri il link GitHub che compare e lascia aperta questa finestra.
call copilot "--additional-mcp-config=@%RUNTIME%\session.json"
set "RESULT=%ERRORLEVEL%"
popd
if not "%RESULT%"=="0" goto failed
exit /b 0

:install
where winget.exe >nul 2>&1
if errorlevel 1 (
  echo WinGet non disponibile. Per installare %1 serve App Installer di Microsoft.
  exit /b 1
)
echo Installazione di %1 ...
winget install --id "%1" --exact --source winget
exit /b %ERRORLEVEL%

:pathIssue
echo Un prerequisito non e' disponibile nel PATH. Riapri il file dopo l'installazione.
:failed
echo Avvio interrotto. Il messaggio precedente indica il passaggio da correggere.
pause
exit /b 1
