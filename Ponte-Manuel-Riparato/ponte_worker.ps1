param(
    [Parameter(Mandatory)][string]$Mailbox,
    [Parameter(Mandatory)][string]$Workspace
)

$ErrorActionPreference = 'Stop'
$utf8 = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = $utf8

$runspace = [System.Management.Automation.Runspaces.RunspaceFactory]::CreateRunspace()
$runspace.Open()
$runspace.SessionStateProxy.Path.SetLocation($Workspace) | Out-Null

$begin = [powershell].GetMethods() | Where-Object {
    $_.Name -eq 'BeginInvoke' -and $_.IsGenericMethodDefinition -and
    $_.GetGenericArguments().Count -eq 2 -and $_.GetParameters().Count -eq 2
} | Select-Object -First 1
$begin = $begin.MakeGenericMethod([psobject], [psobject])
$requestDirectory = Join-Path $Mailbox 'requests'

try {
    while (-not [IO.File]::Exists((Join-Path $Mailbox 'stop'))) {
        if (-not [IO.Directory]::Exists($requestDirectory)) {
            Start-Sleep -Milliseconds 100
            continue
        }
        $queued = Get-ChildItem -LiteralPath $requestDirectory -Filter '*.json' -File |
            Sort-Object Name | Select-Object -First 1
        if ($null -eq $queued) {
            Start-Sleep -Milliseconds 100
            continue
        }

        $requestPath = $queued.FullName
        $handle = [IO.File]::Open(
            $requestPath,
            [IO.FileMode]::Open,
            [IO.FileAccess]::Read,
            [IO.FileShare]::Read
        )
        $reader = [IO.StreamReader]::new($handle, $utf8)
        try {
            $request = $reader.ReadToEnd() | ConvertFrom-Json
        } finally {
            $reader.Dispose()
        }
        # Each action has its own immutable queue file; consume once before execution.
        [IO.File]::Delete($requestPath)

        $ps = [powershell]::Create()
        $ps.Runspace = $runspace
        $runspace.SessionStateProxy.SetVariable('LASTEXITCODE', 0)
        $scriptText = [IO.File]::ReadAllText($request.script_path)

        # Stesso runspace e stesso scope per ogni azione.
        [void]$ps.AddScript($scriptText, $false)

        $output = [System.Management.Automation.PSDataCollection[psobject]]::new()
        $inputData = [System.Management.Automation.PSDataCollection[psobject]]::new()
        $inputData.Complete()

        $invokeArgs = [object[]]::new(2)
        $invokeArgs[0] = $inputData
        $invokeArgs[1] = $output

        $writer = [IO.StreamWriter]::new(
            [string]$request.output_path, $false, $utf8
        )
        $writer.AutoFlush = $true
        $errorsSeen = 0
        $failure = $null

        try {
            $async = $begin.Invoke($ps, $invokeArgs)
            do {
                foreach ($item in $output.ReadAll()) {
                    $writer.WriteLine([string]$item)
                }
                foreach ($item in $ps.Streams.Error.ReadAll()) {
                    $errorsSeen++
                    $writer.WriteLine('[Error] ' + [string]$item)
                }
                foreach ($name in @(
                    'Warning', 'Verbose', 'Debug', 'Information', 'Progress'
                )) {
                    foreach ($item in $ps.Streams.$name.ReadAll()) {
                        $writer.WriteLine(
                            '[' + $name + '] ' + [string]$item
                        )
                    }
                }
                if (-not $async.IsCompleted) {
                    Start-Sleep -Milliseconds 100
                }
            } while (-not $async.IsCompleted)

            try {
                [void]$ps.EndInvoke($async)
            } catch {
                $failure = $_.ToString()
            }

            foreach ($item in $output.ReadAll()) {
                $writer.WriteLine([string]$item)
            }
            foreach ($item in $ps.Streams.Error.ReadAll()) {
                $errorsSeen++
                $writer.WriteLine('[Error] ' + [string]$item)
            }
            foreach ($name in @(
                'Warning', 'Verbose', 'Debug', 'Information', 'Progress'
            )) {
                foreach ($item in $ps.Streams.$name.ReadAll()) {
                    $writer.WriteLine(
                        '[' + $name + '] ' + [string]$item
                    )
                }
            }

            if ($failure) {
                $writer.WriteLine('[Failure] ' + $failure)
            }
            $nativeExit = $runspace.SessionStateProxy.GetVariable('LASTEXITCODE')
            $exitCode = if ($null -eq $nativeExit) {
                0
            } else {
                [int]$nativeExit
            }

            if ($failure -or $errorsSeen -gt 0 -or $ps.HadErrors) {
                if ($exitCode -eq 0) {
                    $exitCode = 1
                }
            }

            $result = [ordered]@{
                id = $request.id
                exit_code = $exitCode
                native_exit_code = $nativeExit
                error_count = $errorsSeen
                failure = $failure
                description = $request.description
                cwd = $runspace.SessionStateProxy.Path.CurrentLocation.Path
                worker_pid = $PID
            }

            $writer.Dispose()
            $temporary = $request.result_path + '.tmp'
            [IO.File]::WriteAllText(
                $temporary,
                ($result | ConvertTo-Json -Depth 5 -Compress),
                $utf8
            )
            [IO.File]::Move($temporary, $request.result_path)
        } finally {
            $writer.Dispose()
            $ps.Dispose()
            $inputData.Dispose()
            $output.Dispose()
        }
    }
} finally {
    $runspace.Dispose()
}
