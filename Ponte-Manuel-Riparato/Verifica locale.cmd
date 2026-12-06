@echo off
setlocal
set "PONTE_PYTHON=%~dp0python-riserva\python.exe"
if exist "%PONTE_PYTHON%" goto python
set "PONTE_PYTHON=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if exist "%PONTE_PYTHON%" goto python
for /f "delims=" %%P in ('where.exe python.exe 2^>nul') do (
    if %%~zP GTR 0 (
        set "PONTE_PYTHON=%%P"
        goto python
    )
)
echo Python locale non trovato.
set "PONTE_EXIT=1"
goto end

:python
"%PONTE_PYTHON%" -B "%~dp0ciclo.py" self-test
set "PONTE_EXIT=%ERRORLEVEL%"

:end
if /i not "%~1"=="--senza-pausa" pause
exit /b %PONTE_EXIT%
