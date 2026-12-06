$ErrorActionPreference = "Stop"

Get-ExecutionPolicy -List | Format-Table -AutoSize

$sdkVersion = "10.0.404"
$repoRoot = Split-Path -Parent $PSScriptRoot
$toolsPath = Join-Path $repoRoot ".tools"
$installPath = Join-Path $toolsPath "dotnet"
$zipPath = Join-Path $toolsPath "dotnet-sdk-$sdkVersion-win-x64.zip"
$metadataUrl = "https://builds.dotnet.microsoft.com/dotnet/release-metadata/10.0/releases.json"

if ((Test-Path (Join-Path $installPath "dotnet.exe")) -and
    (Test-Path (Join-Path $installPath "sdk\$sdkVersion\NuGet.Build.Tasks.dll"))) {
    $env:DOTNET_ROOT = $installPath
    & (Join-Path $installPath "dotnet.exe") --version
    if ($LASTEXITCODE -eq 0) {
        exit 0
    }
    throw "Lo SDK locale esiste ma non si avvia correttamente."
}

New-Item -ItemType Directory -Force -Path $toolsPath | Out-Null
$releaseMetadata = Invoke-RestMethod -Uri $metadataUrl
$release = $releaseMetadata.releases |
    Where-Object { $_.sdk.version -eq $sdkVersion } |
    Select-Object -First 1
if ($null -eq $release) {
    throw "La release .NET SDK $sdkVersion non è presente nei metadati Microsoft."
}

$sdkFile = $release.sdk.files |
    Where-Object { $_.rid -eq "win-x64" -and $_.name -eq "dotnet-sdk-win-x64.zip" } |
    Select-Object -First 1
if ($null -eq $sdkFile) {
    throw "Archivio win-x64 non presente nei metadati Microsoft per .NET SDK $sdkVersion."
}

if ([Net.ServicePointManager]::SecurityProtocol -notmatch "Tls12") {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
}
$ProgressPreference = "SilentlyContinue"
Invoke-WebRequest -Uri $sdkFile.url -OutFile $zipPath
$actualHash = (Get-FileHash -Path $zipPath -Algorithm SHA512).Hash.ToLowerInvariant()
$expectedHash = $sdkFile.hash.ToLowerInvariant()
if ($actualHash -ne $expectedHash) {
    Remove-Item -LiteralPath $zipPath
    throw "Verifica SHA-512 non riuscita per l'archivio .NET SDK."
}

New-Item -ItemType Directory -Force -Path $installPath | Out-Null
Expand-Archive -LiteralPath $zipPath -DestinationPath $installPath -Force
Remove-Item -LiteralPath $zipPath
$env:DOTNET_ROOT = $installPath
& (Join-Path $installPath "dotnet.exe") --version
if ($LASTEXITCODE -ne 0) {
    throw "Verifica dello SDK locale non riuscita."
}
