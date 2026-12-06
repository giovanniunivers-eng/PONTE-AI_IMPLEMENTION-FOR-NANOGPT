namespace PonteAI.Core.Commands;

public sealed record PowerShellResult(string StandardOutput, string StandardError, int ExitCode);

public interface IPowerShellExecutor
{
    Task<PowerShellResult> ExecuteAsync(string script, TimeSpan timeout, CancellationToken cancellationToken);
}
