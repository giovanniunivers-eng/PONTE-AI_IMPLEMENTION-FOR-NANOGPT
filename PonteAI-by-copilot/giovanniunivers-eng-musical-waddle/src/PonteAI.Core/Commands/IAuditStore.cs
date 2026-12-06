namespace PonteAI.Core.Commands;

public interface IAuditStore
{
    Task InitializeAsync(CancellationToken cancellationToken);
    Task AppendAsync(CommandAuditEntry entry, CancellationToken cancellationToken);
    Task<IReadOnlyList<CommandAuditEntry>> GetRecentAsync(int count, CancellationToken cancellationToken);
    Task<IReadOnlyList<CommandAuditEntry>> GetPendingAsync(CancellationToken cancellationToken);
}
