$ErrorActionPreference = 'Stop'
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$compiler = Join-Path $env:windir 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$folder = Join-Path $desktop 'Ponte Manuel'
[void][IO.Directory]::CreateDirectory($folder)
$target = Join-Path $env:TEMP ('PonteManuel-'+[guid]::NewGuid().ToString('N')+'.exe')
& $compiler /nologo /optimize+ /target:exe "/out:$target" (Join-Path $PSScriptRoot 'Ponte.cs')
if ($LASTEXITCODE -ne 0) { throw 'Compilazione non riuscita' }
try {
    foreach ($row in Get-Content -LiteralPath (Join-Path $PSScriptRoot 'Azioni.tsv')) {
        $name = $row.Split('|')[0]
        if ($name -notmatch '^(?:(?:Applicazioni|Assistenza|Servizi)\\)?[a-zA-Z0-9 ]+$') { throw 'Nome comando non valido.' }
        $out = Join-Path $folder ($name+'.exe')
        [void][IO.Directory]::CreateDirectory((Split-Path $out))
        Copy-Item -LiteralPath $target -Destination $out -Force -ErrorAction Stop
    }
} finally { Remove-Item -LiteralPath $target -ErrorAction SilentlyContinue }
Write-Output $folder
