using System.Diagnostics;
using System.Text;

namespace PonteAI.Core.Commands;

public sealed class PowerShellExecutor : IPowerShellExecutor
{
    public async Task<PowerShellResult> ExecuteAsync(
        string script,
        TimeSpan timeout,
        CancellationToken cancellationToken)
    {
        cancellationToken.ThrowIfCancellationRequested();
        using var timeoutSource = new CancellationTokenSource(timeout);
        using var linkedSource = CancellationTokenSource.CreateLinkedTokenSource(
            cancellationToken,
            timeoutSource.Token);
        var executionToken = linkedSource.Token;

        var encoding = new UTF8Encoding(encoderShouldEmitUTF8Identifier: false);
        var startInfo = new ProcessStartInfo(GetExecutable())
        {
            UseShellExecute = false,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardInputEncoding = encoding,
            StandardOutputEncoding = encoding,
            StandardErrorEncoding = encoding,
            CreateNoWindow = true,
            WorkingDirectory = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile)
        };
        startInfo.ArgumentList.Add("-NoLogo");
        startInfo.ArgumentList.Add("-NoProfile");
        startInfo.ArgumentList.Add("-NonInteractive");
        startInfo.ArgumentList.Add("-Command");
        // Parse the full script in one pass. The stdin console mode runs it line by line.
        startInfo.ArgumentList.Add("""
            [Console]::InputEncoding = [Console]::OutputEncoding = $OutputEncoding = [System.Text.UTF8Encoding]::new($false)
            $ErrorActionPreference = 'Stop'
            $source = [Console]::In.ReadToEnd() + [Environment]::NewLine
            $block = [ScriptBlock]::Create($source)
            # Capture the final status inside the script before invocation resets it.
            if ($block.Ast.EndBlock.Unnamed) {
                $block = [ScriptBlock]::Create($source + [Environment]::NewLine + 'if (-not $?) { exit 1 }')
            }
            & $block
            """);

        using var process = new Process { StartInfo = startInfo };
        if (!process.Start())
        {
            throw new InvalidOperationException("Impossibile avviare PowerShell.");
        }

        try
        {
            var outputTask = ReadLimitedAsync(process.StandardOutput, executionToken);
            var errorTask = ReadLimitedAsync(process.StandardError, executionToken);
            await process.StandardInput.WriteAsync(script.AsMemory(), executionToken).ConfigureAwait(false);
            await process.StandardInput.FlushAsync(executionToken).ConfigureAwait(false);
            process.StandardInput.Close();

            await Task.WhenAll(process.WaitForExitAsync(executionToken), outputTask, errorTask).ConfigureAwait(false);
            return new PowerShellResult(
                await outputTask.ConfigureAwait(false),
                await errorTask.ConfigureAwait(false),
                process.ExitCode);
        }
        catch (OperationCanceledException)
        {
            if (!process.HasExited)
            {
                try
                {
                    process.Kill(entireProcessTree: true);
                }
                catch (InvalidOperationException) when (process.HasExited)
                {
                    // PowerShell exited between the state check and the termination request.
                }
                await process.WaitForExitAsync(CancellationToken.None).ConfigureAwait(false);
            }

            if (timeoutSource.IsCancellationRequested && !cancellationToken.IsCancellationRequested)
            {
                throw new TimeoutException("Il comando PowerShell ha superato il limite di tempo.");
            }

            throw;
        }
    }

    internal static string GetExecutable()
    {
        var configured = Environment.GetEnvironmentVariable("PONTEAI_POWERSHELL");
        if (!string.IsNullOrWhiteSpace(configured))
        {
            return configured;
        }

        var system = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.System), "WindowsPowerShell", "v1.0", "powershell.exe");
        return FindOnPath("pwsh.exe") ?? (File.Exists(system) ? system : "powershell.exe");
    }

    private static string? FindOnPath(string executable)
    {
        var path = Environment.GetEnvironmentVariable("PATH");
        if (path is null)
        {
            return null;
        }

        return path.Split(Path.PathSeparator)
            .Select(directory => Path.Combine(directory, executable))
            .FirstOrDefault(File.Exists);
    }

    private static async Task<string> ReadLimitedAsync(StreamReader reader, CancellationToken cancellationToken)
    {
        const int maximumCharacters = 64_000;
        var buffer = new char[4_096];
        var output = new StringBuilder(maximumCharacters);
        var truncated = false;
        int read;
        while ((read = await reader.ReadAsync(buffer.AsMemory(), cancellationToken).ConfigureAwait(false)) > 0)
        {
            var remaining = maximumCharacters - output.Length;
            var accepted = Math.Min(remaining, read);
            if (accepted > 0)
            {
                output.Append(buffer, 0, accepted);
            }

            truncated |= accepted < read;
        }

        if (truncated)
        {
            output.Append("\n[Output troncato a 64.000 caratteri]");
        }

        return output.ToString();
    }
}
