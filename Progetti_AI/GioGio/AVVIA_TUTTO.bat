@echo off
setlocal
title GioGio Cyber-Medical Suite - Esecuzione Automatica
cd /d "D:\Progetti_AI\GioGio"
if errorlevel 1 goto :errore
set "PYTHON_EXE=D:\Progetti_AI\GioGio\.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
    echo ERRORE: interprete Python non trovato.
    exit /b 1
)
for %%F in ("neuro\generate_clinical_docs_and_plates.py" "neuro\generate_6_videos_suite.py") do (
    if not exist "%%~F" (
        echo ERRORE: percorso richiesto non trovato: %%~F
        exit /b 1
    )
)
echo ============================================================
echo  AVVIO SUITE COMPLETA GIOGIO (20 DICOM + 6 VIDEO + TAVOLE HD)
echo ============================================================
echo [1/4] Verifica e installazione librerie Python nel .venv...
"%PYTHON_EXE%" -m pip install -q pydicom nibabel scipy matplotlib Pillow "imageio[ffmpeg]" opencv-python python-docx
if errorlevel 1 goto :errore
echo [2/4] Generazione Tavole HD-EEG 256ch e Biomeccanica Rachide...
"%PYTHON_EXE%" neuro\generate_clinical_docs_and_plates.py
if errorlevel 1 goto :errore
echo [3/4] Scansione DICOM reali e rendering 6 Video MP4 1080p...
"%PYTHON_EXE%" neuro\generate_6_videos_suite.py
if errorlevel 1 goto :errore
if not exist "D:\Progetti_AI\GioGio\anteprime\" (
    echo ERRORE: directory anteprime non trovata.
    exit /b 1
)
echo [4/4] Apertura Dashboard su http://localhost:8080 ...
start "" "http://localhost:8080"
if errorlevel 1 goto :errore
"%PYTHON_EXE%" -m http.server 8080 --bind 127.0.0.1 --directory anteprime
if errorlevel 1 goto :errore
pause
exit /b 0

:errore
set "EXIT_CODE=%errorlevel%"
echo ERRORE: avvio interrotto, codice %EXIT_CODE%.
exit /b %EXIT_CODE%
