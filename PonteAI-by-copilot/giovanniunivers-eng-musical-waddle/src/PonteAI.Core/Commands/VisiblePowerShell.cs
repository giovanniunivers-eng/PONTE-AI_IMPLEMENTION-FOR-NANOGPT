using System.Diagnostics;

namespace PonteAI.Core.Commands;

public static class VisiblePowerShell
{
    public static void OpenInteractive()
    {
        using var process = Process.Start(CreateStartInfo(PowerShellExecutor.GetExecutable(),
            Environment.GetFolderPath(Environment.SpecialFolder.UserProfile)))
            ?? throw new InvalidOperationException("Impossibile aprire la finestra PowerShell.");
    }

    public static Task<int> CheckSlicerAsync(TimeSpan timeout, CancellationToken cancellationToken = default)
    {
        var startInfo = CreateNonInteractiveStartInfo(PowerShellExecutor.GetExecutable(),
            Environment.GetFolderPath(Environment.SpecialFolder.UserProfile));
        startInfo.ArgumentList.Add("-Command");
        startInfo.ArgumentList.Add(SlicerPowerShellStatus.Script);
        return RunAsync(startInfo, timeout, cancellationToken);
    }

    internal static ProcessStartInfo CreateNonInteractiveStartInfo(string executable, string workingDirectory)
    {
        var startInfo = CreateStartInfo(executable, workingDirectory);
        startInfo.ArgumentList.Add("-NoLogo");
        startInfo.ArgumentList.Add("-NoProfile");
        startInfo.ArgumentList.Add("-NonInteractive");
        return startInfo;
    }

    private static ProcessStartInfo CreateStartInfo(string executable, string workingDirectory) => new(executable)
    {
        // ShellExecute gives a console application its own visible console.
        UseShellExecute = true,
        WindowStyle = ProcessWindowStyle.Normal,
        WorkingDirectory = workingDirectory
    };

    internal static async Task<int> RunAsync(
        ProcessStartInfo startInfo, TimeSpan timeout, CancellationToken cancellationToken)
    {
        using var timeoutSource = new CancellationTokenSource(timeout);
        using var linkedSource = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken, timeoutSource.Token);
        linkedSource.Token.ThrowIfCancellationRequested();
        using var process = Process.Start(startInfo)
            ?? throw new InvalidOperationException("Impossibile aprire la finestra PowerShell.");
        try
        {
            await process.WaitForExitAsync(linkedSource.Token).ConfigureAwait(false);
            return process.ExitCode;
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
                throw new TimeoutException("La procedura PowerShell ha superato il limite di tempo.");
            }
            throw;
        }
    }
}
