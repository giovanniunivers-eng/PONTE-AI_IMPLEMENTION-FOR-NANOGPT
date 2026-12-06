#Requires -Version 5.1
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

function Get-ApplicationPath([string]$Name) {
    $app = Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($app) { return $app.Source }
}

function Install-PortableZip($Name, $Uri, $Hash, $Destination, $RelativeExe) {
    $exe = Join-Path $Destination $RelativeExe
    if (Test-Path -LiteralPath $exe -PathType Leaf) { return $exe }
    Write-Host "Scaricamento di $Name dal sito ufficiale..."
    $stage = Join-Path (Split-Path $Destination) ('download-' + [guid]::NewGuid().ToString('N'))
    [void][IO.Directory]::CreateDirectory($stage)
    try {
        $zip = Join-Path $stage 'download.zip'
        $files = Join-Path $stage 'files'
        $curl = Get-ApplicationPath 'curl.exe'
        if ($curl) {
            & $curl --fail --location --silent --show-error --retry 2 --connect-timeout 20 --output $zip $Uri
        }
        if (!$curl -or $LASTEXITCODE -ne 0) {
            [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
            Invoke-WebRequest -UseBasicParsing -Uri $Uri -OutFile $zip
        }
        if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $Hash) {
            throw "Verifica SHA-256 fallita per $Name."
        }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory($zip, $files)
        if (!(Test-Path -LiteralPath (Join-Path $files $RelativeExe) -PathType Leaf)) {
            throw "Eseguibile di $Name assente dal pacchetto."
        }
        try { [IO.Directory]::Move($files, $Destination) }
        catch { if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { throw } }
        return $exe
    } finally {
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    }
}

function Test-CopilotCli([string]$File) {
    if (!$File -or !(Test-Path -LiteralPath $File -PathType Leaf)) { return $false }
    $helpText = & $File --help | Out-String
    return ($LASTEXITCODE -eq 0 -and $helpText.Contains('--additional-mcp-config'))
}

try {
    $project = 'D:\Progetti_AI\GioGio'
    if (!(Test-Path -LiteralPath $project -PathType Container)) { throw "Cartella di progetto assente: $project" }
    Set-Location -LiteralPath $project
    $base = Join-Path $env:LOCALAPPDATA 'GioGio-MCP'
    $runtime = Join-Path $base 'v1'
    [void][IO.Directory]::CreateDirectory($runtime)
    $archCode = $env:PROCESSOR_ARCHITEW6432
    if (!$archCode) { $archCode = $env:PROCESSOR_ARCHITECTURE }
    $arch = switch ($archCode) {
        'AMD64' { 'x64' }
        'ARM64' { 'arm64' }
        default { throw "Architettura non supportata da Copilot CLI per Windows: $archCode" }
    }
    # Child tools use their normal PowerShell execution policy.
    Remove-Item Env:PSExecutionPolicyPreference -ErrorAction SilentlyContinue
    $env:Path = "$env:ProgramFiles\PowerShell\7;$env:ProgramFiles\nodejs;$env:LOCALAPPDATA\Microsoft\WinGet\Links;$env:APPDATA\npm;$env:Path"

    $pwsh = Get-ApplicationPath 'pwsh.exe'
    if (!$pwsh) {
        $hash = @{
            x64 = '02FE458BE20493FBDF43F61EA20610B811EE6C738AB1676C61B9CFCD1A33C860'
            arm64 = 'BBDE9DDA31D148415ECCB5FBE1638E6400A144187B006E5B3FD8EC2F39D781BE'
        }
        $pwsh = Install-PortableZip 'PowerShell 7' "https://github.com/PowerShell/PowerShell/releases/download/v7.6.6/PowerShell-7.6.6-win-$arch.zip" $hash[$arch] (Join-Path $base "PowerShell-7.6.6-$arch") 'pwsh.exe'
    }
    & $pwsh -NoProfile -NonInteractive -Command 'if ($PSVersionTable.PSVersion.Major -lt 7) { exit 1 }; exit 0'
    if ($LASTEXITCODE -ne 0) { throw "PowerShell 7 non si avvia: $pwsh" }
    $env:PWSH_MCP_EXE = $pwsh
    $env:Path = (Split-Path $pwsh) + ';' + $env:Path

    $node = Get-ApplicationPath 'node.exe'
    $nodeReady = $false
    if ($node) {
        & $node -e 'process.exit(parseInt(process.versions.node) >= 24 ? 0 : 1)'
        $nodeReady = $LASTEXITCODE -eq 0 -and (Test-Path -LiteralPath (Join-Path (Split-Path $node) 'npm.cmd'))
    }
    if (!$nodeReady) {
        $hash = @{
            x64 = 'd2046d28c2c3dcd211ac5145c0bf30e2047ef9dfb306693c8c6e2eccd8b95fa5'
            arm64 = 'a0c807319fede24c4a0d8f84564c82a619bd313b16b10c007c383c2609e99171'
        }
        $name = "node-v24.22.1-win-$arch"
        $node = Install-PortableZip 'Node.js 24 LTS' "https://nodejs.org/dist/v24.22.1/$name.zip" $hash[$arch] (Join-Path $base $name) "$name\node.exe"
    }
    $env:Path = (Split-Path $node) + ';' + $env:Path
    $npm = Join-Path (Split-Path $node) 'npm.cmd'
    & $node --version
    if ($LASTEXITCODE -ne 0) { throw "Node.js non si avvia: $node" }
    & $npm --version
    if ($LASTEXITCODE -ne 0) { throw "npm non si avvia: $npm" }

    $cliDir = Join-Path $base 'copilot-cli'
    $privateCli = Join-Path $cliDir 'node_modules\.bin\copilot.cmd'
    $cli = $privateCli
    if (!(Test-CopilotCli $cli)) {
        $cli = Get-ApplicationPath 'copilot'
        if ($cli -and $cli -like '*\Microsoft\WindowsApps\*') { $cli = $null }
        if (!(Test-CopilotCli $cli)) {
            Write-Host 'Installazione di GitHub Copilot CLI dal registro npm...'
            & $npm install --prefix $cliDir --no-audit --no-fund --include=optional --ignore-scripts=false '@github/copilot@1.0.109'
            if ($LASTEXITCODE -ne 0) { throw "Installazione npm di GitHub Copilot CLI fallita (codice $LASTEXITCODE)." }
            $cli = $privateCli
            if (!(Test-CopilotCli $cli)) { throw "GitHub Copilot CLI non supera la verifica di avvio: $cli" }
        }
    }

    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'package.json'), (Join-Path $PSScriptRoot 'package-lock.json') -Destination $runtime -Force
    & $npm install --prefix $runtime --prefer-offline --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw "Installazione npm dei server MCP fallita (codice $LASTEXITCODE)." }
    & $node (Join-Path $PSScriptRoot 'verifica.cjs') $runtime $project
    if ($LASTEXITCODE -ne 0) { throw 'Verifica dei due server MCP fallita.' }
    Write-Host 'In Copilot digita /remote on e apri il link GitHub. Lascia questa finestra aperta.'
    & $cli "--additional-mcp-config=@$(Join-Path $runtime 'session.json')"
    exit $LASTEXITCODE
} catch {
    Write-Host ("GioGio - " + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
