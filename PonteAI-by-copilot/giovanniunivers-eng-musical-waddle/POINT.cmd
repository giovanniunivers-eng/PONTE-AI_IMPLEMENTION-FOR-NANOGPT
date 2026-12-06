@echo off
setlocal
set "ROOT=%~dp0"
set "DOTNET_ROOT=%ROOT%.tools\dotnet"
set "APP=%ROOT%src\PonteAI.Cli\bin\Debug\net10.0-windows\PonteAI.Cli.dll"
if not exist "%DOTNET_ROOT%\dotnet.exe" (
  echo SDK locale assente. Eseguire prima tools\Setup-Sdk.ps1. 1>&2
  exit /b 1
)
if not exist "%APP%" (
  echo CLI non compilata. Eseguire Avvia-POINT.cmd --build. 1>&2
  exit /b 1
)
"%DOTNET_ROOT%\dotnet.exe" "%APP%" %*
exit /b %ERRORLEVEL%
