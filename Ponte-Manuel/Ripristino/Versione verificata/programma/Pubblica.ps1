$ErrorActionPreference='Stop'
$desk=Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Ponte Manuel'
& (Join-Path $PSScriptRoot 'Compila.ps1')
$restore=Join-Path $desk 'Ripristino'
[void][IO.Directory]::CreateDirectory($restore)
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'GUIDA.md') -Destination (Join-Path $desk 'LEGGIMI - come usare il ponte.md') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Ripristina.ps1') -Destination (Join-Path $restore 'Ripristina.ps1') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Comandi per gli assistenti.txt') -Destination (Join-Path $desk 'Assistenza\Comandi per gli assistenti.txt') -Force
foreach ($entry in @(@('Ripara il ponte','-Ripara'),@('Ripristina la versione',''),@('Verifica la copia','-Verifica'))) {
    # Usa righe esplicite per mantenere il parametro sul medesimo comando CMD.
    $content = "@echo off`r`npowershell.exe -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File `"%~dp0Ripristina.ps1`" " + $entry[1] + "`r`nexit /b %errorlevel%`r`n"
    [IO.File]::WriteAllText((Join-Path $restore ($entry[0]+'.cmd')),$content,[Text.Encoding]::ASCII)
}
. (Join-Path $PSScriptRoot 'Motore.ps1')
$python=Get-PontePython
& $python -B (Join-Path $PSScriptRoot 'Crea-copia.py') $desk
if ($LASTEXITCODE -ne 0) {throw 'Creazione archivio fallita'}
