param(
    [switch]$UpdateLockFiles
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$sdkPath = Join-Path $repoRoot ".tools\dotnet"
$dotnet = Join-Path $sdkPath "dotnet.exe"

if (-not (Test-Path $dotnet)) {
    throw "SDK locale non trovato. Eseguire prima tools\Setup-Sdk.ps1."
}

$env:DOTNET_ROOT = $sdkPath
$env:PATH = "$sdkPath;$env:PATH"
Set-Location $repoRoot

$restoreArguments = @("restore", "PonteAI.slnx", "-p:RestorePackagesWithLockFile=true")
$lockFiles = Get-ChildItem -Path $repoRoot -Filter "packages.lock.json" -Recurse -File
$projects = Get-ChildItem -Path $repoRoot -Filter "*.csproj" -Recurse -File
if (-not $UpdateLockFiles -and $projects.Count -gt 0 -and $lockFiles.Count -eq $projects.Count) {
    $restoreArguments += "--locked-mode"
}

& $dotnet @restoreArguments 2>&1 | Tee-Object -FilePath (Join-Path $repoRoot ".restore.log")
$restoreExitCode = $LASTEXITCODE
Set-Content -Path (Join-Path $repoRoot ".restore.exitcode") -Value $restoreExitCode
if ($restoreExitCode -ne 0) {
    throw "Ripristino NuGet non riuscito (codice $restoreExitCode). Consultare .restore.log."
}

& $dotnet build "PonteAI.slnx" --no-restore
if ($LASTEXITCODE -ne 0) {
    throw "Build della soluzione non riuscita."
}

& $dotnet test "tests\PonteAI.Tests\PonteAI.Tests.csproj" --no-build --no-restore
if ($LASTEXITCODE -ne 0) {
    throw "Test unitari non riusciti."
}

Write-Host "Build e test unitari completati. Il test UI FlaUI richiede una sessione desktop interattiva."
