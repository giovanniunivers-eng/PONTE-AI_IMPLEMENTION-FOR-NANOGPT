$ErrorActionPreference = 'Stop'
$env:PSModulePath = (Join-Path $PSHOME 'Modules')+';'+$env:PSModulePath
$env:PYTHONUTF8 = '1'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
$runtime = Join-Path $PSScriptRoot 'runtime.py'
try {
    . (Join-Path $PSScriptRoot 'Motore.ps1')
    $action = if ($args.Count) { $args[0] } else { 'pannello' }
    if ($action -in 'app-on','app-off','app-apri','app-stato','assistente','diagnostica') {
        & (Join-Path $PSScriptRoot 'Assistenza.ps1') @args
        exit 0
    }
    if ($action -in 'auto-on','auto-off') {
        & (Join-Path $PSScriptRoot 'Accesso.ps1') $action
        exit 0
    }
    if ($action -in 'ripristina','ripara') {
        $restore = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Ponte Manuel\Ripristino\Ripristina.ps1'
        & $restore -Ripara:($action -eq 'ripara')
        exit $LASTEXITCODE
    }
    $stateDir = Join-Path $PSScriptRoot 'stato-locale'
    [void][IO.Directory]::CreateDirectory($stateDir)
    $pause = Join-Path $stateDir 'arresto-volontario'
    if ($action -eq 'ferma') { [IO.File]::WriteAllText($pause, [DateTime]::UtcNow.ToString('o')) }
    if ($action -in 'avvia','accesso','ripara','pannello','collega') {
        if (Test-Path -LiteralPath $pause) { Remove-Item -LiteralPath $pause }
    }
    try { $python = Get-PontePython } catch {
        if ($action -notin 'avvia','accesso','collega','pannello') { throw }
        $restore = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Ponte Manuel\Ripristino\Ripristina.ps1'
        & (Join-Path $PSHOME 'powershell.exe') -NoProfile -ExecutionPolicy RemoteSigned -File $restore -SoloFile
        if ($LASTEXITCODE) { throw 'Recupero della copia locale di Python fallito.' }
        $python = Get-PontePython
    }
    if ($action -in 'avvia','accesso','ripara','pannello','collega') {
        # Start after the initial launch to avoid a competing request for its lock.
        if ($action -ne 'collega') {
            & $python -B -X utf8 $runtime avvia
            $startCode = $LASTEXITCODE
            Start-PonteSupervisor
            if ($action -ne 'pannello') { exit $startCode }
        } else {
            try { $null=Invoke-RestMethod 'http://127.0.0.1:9222/json/version' -TimeoutSec 2 }
            catch { & $python -B -X utf8 $runtime avvia | Out-Host }
            Start-PonteSupervisor
        }
    }
    if ($args.Count) {
        & $python -B -X utf8 $runtime @args
        exit $LASTEXITCODE
    }
    $Host.UI.RawUI.WindowTitle = 'Ponte Manuel'
    do {
        Write-Host ''
        Write-Host '1 Stato   2 Ricollega   3 Leggi Gemini   4 Leggi Venice   5 Apri configurazione'
        Write-Host '6 Scegli profilo AI   7 Scrivi ad AI   8 Avvio automatico ON/OFF   9 Ferma runtime'
        Write-Host '10 Esegui file Python/PowerShell   11 Invia file a una chat   12 Diagnostica   0 Chiudi pannello'
        $choice = Read-Host 'Scelta'
        switch ($choice) {
            '1' { & $python -B $runtime stato }
            '2' { & $python -B $runtime avvia }
            '3' { & $python -B $runtime leggi gemini }
            '4' { & $python -B $runtime leggi venice }
            '5' { & $python -B $runtime configura }
            '6' { & $python -B $runtime profili; $name = Read-Host 'Nome profilo'; if ($name) { & $python -B $runtime profilo $name } }
            '7' { $question = Read-Host 'Testo da inviare al provider selezionato (si applica la sua tariffa)'; if ($question) { $question | & $python -B $runtime chiedi - } }
            '8' { $action = Read-Host 'Digita ON oppure OFF'; if ($action -in 'ON','OFF') { & $python -B $runtime ('auto-' + $action.ToLowerInvariant()) } }
            '9' { [IO.File]::WriteAllText($pause, 'manuale'); & $python -B $runtime ferma }
            '10' { $file = Read-Host 'Percorso del tuo script .py o .ps1'; if ($file) { & $python -B $runtime esegui ($file.Trim('"')) } }
            '11' {
                $channel = Read-Host 'Chat (gemini, venice o chatgpt)'
                $file = Read-Host 'Percorso del messaggio di testo UTF-8'
                if ($file -and $channel -in 'gemini','venice','chatgpt') { & $python -B $runtime invia $channel ($file.Trim('"')) }
            }
            '12' { & (Join-Path $PSScriptRoot 'Assistenza.ps1') diagnostica }
        }
    } while ($choice -ne '0')
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    if (-not $args.Count) { [void](Read-Host 'Premi Invio') }
    exit 1
}
