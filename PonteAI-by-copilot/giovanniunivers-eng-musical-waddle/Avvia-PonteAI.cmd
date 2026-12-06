@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "DOTNET_ROOT=%CD%\.tools\dotnet"
set "APP=%CD%\src\PonteAI.App\bin\Debug\net10.0-windows\PonteAI.App.exe"
set "BUILD_TARGET=src\PonteAI.App\PonteAI.App.csproj"
if not exist "%DOTNET_ROOT%\dotnet.exe" (
  echo SDK locale assente. Eseguire prima tools\Setup-Sdk.ps1 da PowerShell.
  pause
  exit /b 1
)
set "PATH=%DOTNET_ROOT%;%PATH%"
if /i "%~1"=="--build" (
  set "BUILD_TARGET=PonteAI.slnx"
  goto build
)
if exist "%APP%" goto launch

:build
echo Preparo POINT...
"%DOTNET_ROOT%\dotnet.exe" restore "%BUILD_TARGET%" -p:RestorePackagesWithLockFile=true --locked-mode > .restore.log 2>&1
set "RESTORE_EXIT=%ERRORLEVEL%"
echo %RESTORE_EXIT%> .restore.exitcode
type .restore.log
if not "%RESTORE_EXIT%"=="0" (
  echo Ripristino non riuscito. Consultare .restore.log.
  pause
  exit /b %RESTORE_EXIT%
)
"%DOTNET_ROOT%\dotnet.exe" build "%BUILD_TARGET%" --no-restore --nologo -m:2
if errorlevel 1 (
  echo Build non riuscita.
  pause
  exit /b 1
)

:launch
start "" "%APP%"
exit /b %ERRORLEVEL%
