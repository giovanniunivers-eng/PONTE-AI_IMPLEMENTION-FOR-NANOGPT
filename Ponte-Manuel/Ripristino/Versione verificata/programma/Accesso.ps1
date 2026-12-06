param([Parameter(Mandatory)][ValidateSet('auto-on','auto-off')][string]$Mode)
$ErrorActionPreference = 'Stop'
$startup = [Environment]::GetFolderPath('Startup')
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$exe = Join-Path $desktop 'Ponte Manuel\Avvia il ponte.exe'
$path = Join-Path $startup 'Ponte Manuel - accesso.lnk'
$ws = New-Object -ComObject WScript.Shell
$description = 'Ponte Manuel - runtime personale dopo accesso'
if (Test-Path -LiteralPath $path) {
    $existing = $ws.CreateShortcut($path)
    if (($existing.TargetPath -notin $exe,(Join-Path $desktop 'Ponte Manuel.exe')) -or ($existing.Arguments -ne 'accesso') -or ($existing.Description -ne $description)) {
        throw "Il collegamento esistente appartiene a un'altra configurazione: $path"
    }
}
if ($Mode -eq 'auto-off') {
    if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path }
    Write-Output 'Avvio automatico disattivato.'
} else {
    if (!(Test-Path -PathType Leaf -LiteralPath $exe)) { throw "Eseguibile mancante: $exe" }
    $link = $ws.CreateShortcut($path)
    $link.TargetPath = $exe
    $link.Arguments = 'accesso'
    $link.Description = $description
    $link.WorkingDirectory = $PSScriptRoot
    $link.WindowStyle = 7
    $link.Save()
    $check = $ws.CreateShortcut($path)
    if (($check.TargetPath -ne $exe) -or ($check.Arguments -ne 'accesso')) { throw 'Verifica collegamento fallita' }
    Write-Output 'Avvio automatico attivo al prossimo accesso Windows.'
}
