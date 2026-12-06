namespace PonteAI.Core.Commands;

public enum CommandState
{
    PendingApproval,
    Running,
    Completed,
    Rejected,
    Failed,
    TimedOut
}

public enum PredefinedOperation
{
    CurrentDateTime,
    CurrentDirectory,
    PowerShellVersion
}

public static class PredefinedOperationScripts
{
    public static string GetScript(PredefinedOperation operation) => operation switch
    {
        PredefinedOperation.CurrentDateTime => "Get-Date -Format o",
        PredefinedOperation.CurrentDirectory => "(Get-Location).Path",
        PredefinedOperation.PowerShellVersion => "$PSVersionTable.PSVersion.ToString()",
        _ => throw new ArgumentOutOfRangeException(nameof(operation))
    };
}

public sealed record CommandSubmission(
    Guid Id,
    string Source,
    string Script,
    CommandState State,
    DateTimeOffset CreatedAt,
    string? Output = null,
    string? Error = null,
    int? ExitCode = null,
    PredefinedOperation? PredefinedOperation = null);

public sealed record CommandAuditEntry(
    Guid Id,
    string Source,
    string Script,
    string Decision,
    DateTimeOffset CreatedAt,
    DateTimeOffset UpdatedAt,
    string? Output,
    int? ExitCode,
    PredefinedOperation? PredefinedOperation = null);
