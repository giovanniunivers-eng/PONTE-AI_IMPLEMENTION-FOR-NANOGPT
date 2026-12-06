namespace PonteAI.Core.Commands;

internal static class SlicerPowerShellStatus
{
    internal const string Script = """
        $version = '5.12.4'
        $installRoot = Join-Path ([Environment]::GetFolderPath('CommonApplicationData')) 'slicer.org\3D Slicer 5.12.4'
        $launcher = Join-Path $installRoot 'Slicer.exe'
        $application = Join-Path $installRoot 'bin\SlicerApp-real.exe'
        $installed = (Test-Path -LiteralPath $launcher -PathType Leaf) -and
            (Test-Path -LiteralPath $application -PathType Leaf)
        $slicerProcesses = @()
        if ($installed) {
            $slicerProcesses = @(Get-Process -Name 'Slicer', 'SlicerApp-real' -ErrorAction SilentlyContinue |
                Where-Object { $_.Path -in @($launcher, $application) })
        }
        $running = $slicerProcesses.Count -gt 0
        $sceneNodes = $null
        if ($running) {
            try {
                Add-Type -AssemblyName 'System.Net.Http' -ErrorAction Stop
                $handler = [Net.Http.HttpClientHandler]::new()
                $handler.AllowAutoRedirect = $false
                $handler.UseProxy = $false
                $handler.UseCookies = $false
                $client = [Net.Http.HttpClient]::new($handler)
                try {
                    $client.Timeout = [TimeSpan]::FromSeconds(2)
                    $client.MaxResponseContentBufferSize = 4096
                    $response = $client.GetAsync('http://127.0.0.1:2016/health').GetAwaiter().GetResult()
                    try {
                        if ($response.StatusCode -eq 200 -and $response.Content.Headers.ContentType.MediaType -eq 'application/json') {
                            $health = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult() |
                                ConvertFrom-Json -ErrorAction Stop
                            if ($health.ok -is [bool] -and $health.ok -and
                                $health.service -ceq 'Slicer-Interpreter-Local' -and
                                $health.bind -ceq '127.0.0.1' -and
                                $health.authenticated_execution -is [bool] -and $health.authenticated_execution -and
                                $health.slicer_version -is [string] -and
                                $health.slicer_version -cmatch '\A5\.12\.4(?:[-+][A-Za-z0-9._-]{1,40})?\z' -and
                                ($health.pid -is [int] -or $health.pid -is [long]) -and
                                $health.pid -in $slicerProcesses.Id -and
                                ($health.scene_nodes -is [int] -or $health.scene_nodes -is [long]) -and
                                $health.scene_nodes -ge 0 -and $health.scene_nodes -le [int]::MaxValue) {
                                $sceneNodes = [int]$health.scene_nodes
                            }
                        }
                    } finally {
                        $response.Dispose()
                    }
                } finally {
                    $client.Dispose()
                }
            } catch {
                # Missing, unresponsive or invalid health data leaves the service unverified.
            }
        }

        if ($installed) { Write-Output "Installato: Slicer $version" } else { Write-Output "Installato: Slicer $version non rilevato" }
        if ($running) { Write-Output 'Slicer in esecuzione: si' } else { Write-Output 'Slicer in esecuzione: no' }
        if ($null -ne $sceneNodes) {
            Write-Output 'Servizio locale: verificato'
            Write-Output "Nodi della scena: $sceneNodes"
        } else {
            Write-Output 'Servizio locale: non disponibile o non verificato'
        }
        Start-Sleep -Seconds 3
        """;
}
