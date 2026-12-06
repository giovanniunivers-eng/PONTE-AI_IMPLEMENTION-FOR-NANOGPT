function Get-PontePython {
    $aliasPath = (Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    $candidates = @($aliasPath, (Join-Path $PSScriptRoot 'python-riserva\python.exe'))
    foreach ($reg in @(Get-ItemProperty 'HKCU:\Software\Python\PythonCore\*\InstallPath','HKLM:\Software\Python\PythonCore\*\InstallPath' -ErrorAction SilentlyContinue)) {
        if ($reg.ExecutablePath) { $candidates += $reg.ExecutablePath }
    }
    foreach ($candidate in $candidates | Select-Object -Unique) {
        if (!$candidate -or !(Test-Path -LiteralPath $candidate -PathType Leaf)) { continue }
        $probe = New-Object Diagnostics.ProcessStartInfo
        $probe.FileName = $candidate
        $probe.Arguments = '-I -B -c "import ssl,tomllib,winreg,msvcrt,urllib.request,sys;sys.exit(sys.version_info<(3,11))"'
        $probe.CreateNoWindow = $true
        $probe.UseShellExecute = $false
        $probe.RedirectStandardError = $true
        try {
            $proc = [Diagnostics.Process]::Start($probe)
            try {
                if (!$proc.WaitForExit(5000)) { $proc.Kill(); continue }
                if ($proc.ExitCode -eq 0) { return $candidate }
            } finally { $proc.Dispose() }
        } catch { continue }
    }
    throw 'Python indisponibile. Apri Ripristina la versione verificata dalla cartella Ponte Manuel.'
}

function Start-PonteSupervisor {
    $path = Join-Path $PSScriptRoot 'Sorveglia.ps1'
    $ps = Join-Path $PSHOME 'powershell.exe'
    Start-Process -WindowStyle Hidden -FilePath $ps -ArgumentList ('-NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "' + $path + '"') -WorkingDirectory $PSScriptRoot
}

function Get-PonteState {
    $file = Join-Path $PSScriptRoot 'stato-locale\stato.json'
    if (Test-Path -LiteralPath $file) {
        try { return Get-Content -Raw -Encoding UTF8 -LiteralPath $file | ConvertFrom-Json } catch { return }
    }
}
