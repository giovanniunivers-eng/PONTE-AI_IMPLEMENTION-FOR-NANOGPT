$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Motore.ps1')
$stateDir = Join-Path $PSScriptRoot 'stato-locale'
[void][IO.Directory]::CreateDirectory($stateDir)
$mutex = [Threading.Mutex]::new($false, 'Local\PonteManuelSorveglianza')
try { $owned = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $owned = $true }
if (!$owned) { $mutex.Dispose(); return }
$stopFile = Join-Path $stateDir 'arresto-volontario'
$journal = Join-Path $stateDir 'supervisore.txt'
$lastRepair = [datetime]::MinValue
try {
    while (!(Test-Path -LiteralPath $stopFile)) {
        try {
            $locked = $false
            $handle = [IO.File]::Open((Join-Path $stateDir 'runtime.lock'), 'OpenOrCreate','ReadWrite','ReadWrite')
            try {
                try { $handle.Lock(0,1); $handle.Unlock(0,1) } catch [IO.IOException] { $locked = $true }
            } finally { $handle.Dispose() }
            $state = Get-PonteState
            $age = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - $state.controllo
            if ($locked -and $state.pid -and $age -gt 240) {
                # Termina solo il controllore identificato per percorso e per PID.
                $worker = Get-CimInstance Win32_Process -Filter ('ProcessId='+[int]$state.pid)
                $runtime = Join-Path $PSScriptRoot 'runtime.py'
                if ($worker -and $worker.Name -match '^python[\d.]*\.exe$' -and $worker.CommandLine.Contains($runtime) -and $worker.CommandLine -match '\sservizio\s*$' -and
                    ([datetime]::Now - $worker.CreationDate).TotalSeconds -gt 240) {
                    Stop-Process -Id $worker.ProcessId -ErrorAction Stop
                    Set-Content -LiteralPath $journal -Value "$(Get-Date -Format s) Controllore senza aggiornamenti da 240 s. Riavvio richiesto."
                }
            } elseif (!$locked -and !(Test-Path -LiteralPath $stopFile)) {
                $python = Get-PontePython
                $runtime = Join-Path $PSScriptRoot 'runtime.py'
                # avvia usa il lock condiviso e attende la conferma dal servizio.
                & $python -B -X utf8 $runtime avvia *> $null
                $result = $LASTEXITCODE
                Set-Content -LiteralPath $journal -Value "$(Get-Date -Format s) Controllo avvio terminato ($result). Python $python"
                if ($result -notin 0,2) { throw 'Avvio del runtime fallito. Verifica dei componenti locali.' }
            }
        } catch {
            Set-Content -LiteralPath $journal -Value "$(Get-Date -Format s) $($_.Exception.Message)"
            if (([datetime]::UtcNow - $lastRepair).TotalMinutes -ge 15) {
                $lastRepair = [datetime]::UtcNow
                $restore = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Ponte Manuel\Ripristino\Ripristina.ps1'
                if (Test-Path -LiteralPath $restore) {
                    & (Join-Path $PSHOME 'powershell.exe') -NoProfile -ExecutionPolicy RemoteSigned -File $restore -SoloFile *> $null
                }
            }
        }
        Start-Sleep -Seconds 12
    }
} finally { $mutex.ReleaseMutex(); $mutex.Dispose() }
