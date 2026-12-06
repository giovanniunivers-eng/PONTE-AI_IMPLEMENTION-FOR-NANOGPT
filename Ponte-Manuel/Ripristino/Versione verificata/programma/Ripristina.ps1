param([switch]$Verifica,[switch]$Ripara,[switch]$SoloFile)
$ErrorActionPreference = 'Stop'
$env:PSModulePath = (Join-Path $PSHOME 'Modules')+';'+$env:PSModulePath
function Get-Sha256([string]$Path) {
    $reader = [IO.File]::OpenRead($Path)
    $hash = [Security.Cryptography.SHA256]::Create()
    try {return [BitConverter]::ToString($hash.ComputeHash($reader)).Replace('-','')}
    finally {$hash.Dispose(); $reader.Dispose()}
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$desk = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Ponte Manuel'
$program = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Interpreter-Tools\PontePersonale'
$kit = Join-Path $desk 'Ripristino'
$zip = Join-Path $kit 'Versione verificata.zip'
$sum = (Get-Content -LiteralPath (Join-Path $kit 'Versione verificata.sha256') -Raw).Trim()
if ($sum -notmatch '^[a-fA-F0-9]{64}$' -or (Get-Sha256 $zip) -ne $sum) {
    throw 'La copia di ripristino ha una firma SHA-256 diversa da quella salvata. Intervento interrotto.'
}
$lock = [Threading.Mutex]::new($false,'Local\PonteManuelRipristino')
try { $held=$lock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $held=$true }
if (!$held) { throw 'Un ripristino e gia in corso.' }
$stage = Join-Path ([IO.Path]::GetTempPath()) ('PonteRestore-'+[guid]::NewGuid().ToString('N'))
$restoreLog = Join-Path (Split-Path $program) ('Copie prima del ripristino\'+[guid]::NewGuid().ToString('N'))
$applied = [Collections.Generic.List[object]]::new()
try {
    [IO.Compression.ZipFile]::ExtractToDirectory($zip,$stage)
    $manifest = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $stage 'indice.json') | ConvertFrom-Json
    $changes = [Collections.Generic.List[object]]::new()
    foreach ($entry in $manifest) {
        $relative = [string]$entry.path
        if ($relative -match '(^|/)\.\.?(/|$)|[:\\]' -or $relative.StartsWith('/')) { throw 'Percorso archivio non valido.' }
        $parts = $relative -split '/',2
        $base = switch ($parts[0]) { 'programma' {$program} 'desktop' {$desk} 'config' {Split-Path $program} default {throw 'Sezione archivio sconosciuta.'} }
        if ($parts[0] -eq 'config' -and $parts[1] -ne 'ponte-locale.json') { throw 'Configurazione sconosciuta.' }
        $file = Join-Path $stage $relative
        if ((Get-Sha256 $file) -ne $entry.sha256) { throw "File archivio danneggiato. $relative" }
        $dest = Join-Path $base $parts[1]
        if (Test-Path -LiteralPath $dest -PathType Leaf) {
            if ($relative -in 'programma/impostazioni.json','config/ponte-locale.json') {
                try {
                    $cfg = Get-Content -Raw -Encoding UTF8 -LiteralPath $dest | ConvertFrom-Json
                    if (($relative -eq 'programma/impostazioni.json' -and $cfg.profili.($cfg.profilo) -and $cfg.pannello_hf) -or
                        ($relative -eq 'config/ponte-locale.json' -and $cfg.chrome -and $cfg.cdp -and $cfg.channels.gemini.url -and $cfg.channels.openrouter.url)) { continue }
                } catch {}
            }
            if ((Get-Sha256 $dest) -eq $entry.sha256) { continue }
        }
        $changes.Add([pscustomobject]@{From=$file;To=$dest;Original=(Join-Path $restoreLog $relative);Existed=(Test-Path -LiteralPath $dest -PathType Leaf)})
    }
    if (!$Verifica) {
        foreach ($change in $changes) {
            if ($change.Existed) {
                [void][IO.Directory]::CreateDirectory((Split-Path $change.Original))
                [IO.File]::Copy($change.To,$change.Original)
            }
            [void][IO.Directory]::CreateDirectory((Split-Path $change.To))
            $applied.Add($change)
            [IO.File]::Copy($change.From,$change.To,$true)
        }
    }
    Write-Output ("Archivio verificato. File controllati: "+$manifest.Count+". File da ripristinare: "+$changes.Count)
    if (!$Verifica -and $changes.Count) {
        Write-Output "Ripristino completato. Copie dei file sostituiti in $restoreLog"
    }
} catch {
    for ($i=$applied.Count-1;$i -ge 0;$i--) {
        $item=$applied[$i]
        if ($item.Existed) { [IO.File]::Copy($item.Original,$item.To,$true) }
        elseif ([IO.File]::Exists($item.To)) { [IO.File]::Delete($item.To) }
    }
    throw
} finally {
    $tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\')+'\'
    if ($stage.StartsWith($tempRoot,[StringComparison]::OrdinalIgnoreCase) -and (Split-Path $stage -Leaf) -match '^PonteRestore-[a-f0-9]{32}$' -and (Test-Path -LiteralPath $stage)) {
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
    $lock.ReleaseMutex(); $lock.Dispose()
}
if (!$Verifica -and !$SoloFile -and ($Ripara -or !(Test-Path -LiteralPath (Join-Path $program 'stato-locale\arresto-volontario')))) {
    $script = Join-Path $program 'Ponte.ps1'
    $ps = Join-Path $PSHOME 'powershell.exe'
    if ($changes.Count) {
        & $ps -NoProfile -ExecutionPolicy RemoteSigned -File $script ferma
        if ($LASTEXITCODE -ne 0) { throw 'File recuperati. Verificare il processo del ponte prima di riavviarlo.' }
    }
    & $ps -NoProfile -ExecutionPolicy RemoteSigned -File $script avvia
    exit $LASTEXITCODE
}
exit 0
