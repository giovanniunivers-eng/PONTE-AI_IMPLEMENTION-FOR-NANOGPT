using System.Collections.Concurrent;

namespace PonteAI.Core.Commands;

public sealed class CommandCoordinator(
    ICommandPolicy policy,
    IPowerShellExecutor executor,
    IAuditStore auditStore)
{
    private readonly ConcurrentDictionary<Guid, CommandSubmission> _commands = new();

    public async Task InitializeAsync(CancellationToken cancellationToken = default)
    {
        await auditStore.InitializeAsync(cancellationToken);
        var pending = await auditStore.GetPendingAsync(cancellationToken);
        foreach (var entry in pending)
        {
            var item = new CommandSubmission(
                entry.Id,
                entry.Source,
                entry.Script,
                CommandState.PendingApproval,
                entry.CreatedAt,
                entry.Output,
                ExitCode: entry.ExitCode,
                PredefinedOperation: entry.PredefinedOperation);
            if (item.PredefinedOperation is not null)
            {
                var rejected = item with
                {
                    State = CommandState.Rejected,
                    Error = "Operazione predefinita annullata all'avvio: la conferma browser non è più attiva."
                };
                await SaveAsync(rejected, cancellationToken);
                continue;
            }

            _commands.TryAdd(item.Id, item);
        }
    }

    public async Task<CommandSubmission> SubmitAsync(
        string source,
        string script,
        CancellationToken cancellationToken = default)
    {
        return await SubmitCoreAsync(source, script, null, cancellationToken);
    }

    public Task<CommandSubmission> SubmitPredefinedAsync(
        string source,
        PredefinedOperation operation,
        CancellationToken cancellationToken = default) =>
        SubmitCoreAsync(source, PredefinedOperationScripts.GetScript(operation), operation, cancellationToken);

    private async Task<CommandSubmission> SubmitCoreAsync(
        string source,
        string script,
        PredefinedOperation? predefinedOperation,
        CancellationToken cancellationToken)
    {
        policy.Validate(script);
        if (string.IsNullOrWhiteSpace(source))
        {
            throw new ArgumentException("La provenienza della richiesta è obbligatoria.", nameof(source));
        }

        var now = DateTimeOffset.UtcNow;
        var item = new CommandSubmission(
            Guid.NewGuid(), source, script, CommandState.PendingApproval, now,
            PredefinedOperation: predefinedOperation);
        if (!_commands.TryAdd(item.Id, item))
        {
            throw new InvalidOperationException("Identificativo di richiesta duplicato.");
        }

        await SaveAsync(item, cancellationToken);
        return item;
    }

    public IReadOnlyList<CommandSubmission> GetPending() =>
        _commands.Values
            .Where(item => item.State == CommandState.PendingApproval)
            .OrderBy(item => item.CreatedAt)
            .ToArray();

    public CommandSubmission? Get(Guid id) =>
        _commands.TryGetValue(id, out var item) ? item : null;

    public async Task<CommandSubmission> EditPendingScriptAsync(
        Guid id,
        string script,
        CancellationToken cancellationToken = default)
    {
        policy.Validate(script);
        var item = GetPendingItem(id);
        if (item.PredefinedOperation is not null)
        {
            throw new InvalidOperationException("Le operazioni predefinite non possono essere modificate.");
        }

        var updated = item with { Script = script };
        if (!_commands.TryUpdate(id, updated, item))
        {
            throw new InvalidOperationException("La richiesta è cambiata mentre veniva modificata.");
        }

        await SaveAsync(updated, cancellationToken);
        return updated;
    }

    public Task<IReadOnlyList<CommandAuditEntry>> GetRecentAuditAsync(
        int count = 100,
        CancellationToken cancellationToken = default) =>
        auditStore.GetRecentAsync(count, cancellationToken);

    public async Task<CommandSubmission> DenyAsync(Guid id, CancellationToken cancellationToken = default)
    {
        var item = GetPendingItem(id);
        var denied = item with { State = CommandState.Rejected };
        if (!_commands.TryUpdate(id, denied, item))
        {
            throw new InvalidOperationException("La richiesta è cambiata prima del rifiuto.");
        }

        await SaveAsync(denied, cancellationToken);
        return denied;
    }

    public async Task<CommandSubmission> ApproveAsync(
        Guid id,
        CancellationToken cancellationToken = default,
        Func<CancellationToken, Task>? beforeExecutionValidation = null)
    {
        var item = GetPendingItem(id);
        var script = item.PredefinedOperation is { } operation
            ? PredefinedOperationScripts.GetScript(operation)
            : item.Script;
        if (item.PredefinedOperation is not null && item.Script != script)
        {
            throw new InvalidOperationException("L'operazione predefinita non corrisponde allo script approvabile.");
        }

        var running = item with { State = CommandState.Running };
        if (!_commands.TryUpdate(id, running, item))
        {
            throw new InvalidOperationException("La richiesta è cambiata prima dell'approvazione.");
        }

        await SaveAsync(running, cancellationToken);

        try
        {
            if (beforeExecutionValidation is not null)
            {
                await beforeExecutionValidation(cancellationToken);
            }

            var result = await executor.ExecuteAsync(script, TimeSpan.FromMinutes(2), cancellationToken);
            var completed = running with
            {
                State = result.ExitCode == 0 ? CommandState.Completed : CommandState.Failed,
                Output = CombineOutput(result.StandardOutput, result.StandardError),
                ExitCode = result.ExitCode
            };
            _commands.TryUpdate(id, completed, running);
            await SaveAsync(completed, cancellationToken);
            return completed;
        }
        catch (TimeoutException ex)
        {
            var timedOut = running with { State = CommandState.TimedOut, Error = ex.Message };
            _commands.TryUpdate(id, timedOut, running);
            await SaveAsync(timedOut, cancellationToken);
            return timedOut;
        }
        catch (OperationCanceledException)
        {
            var cancelled = running with { State = CommandState.Failed, Error = "Esecuzione annullata." };
            _commands.TryUpdate(id, cancelled, running);
            await SaveAsync(cancelled, CancellationToken.None);
            throw;
        }
        catch (Exception ex) when (ex is not OperationCanceledException)
        {
            var failed = running with { State = CommandState.Failed, Error = ex.Message };
            _commands.TryUpdate(id, failed, running);
            await SaveAsync(failed, cancellationToken);
            throw;
        }
    }

    private CommandSubmission GetPendingItem(Guid id)
    {
        if (!_commands.TryGetValue(id, out var item) || item.State != CommandState.PendingApproval)
        {
            throw new InvalidOperationException("La richiesta non esiste o non è più in attesa di approvazione.");
        }

        return item;
    }

    private Task SaveAsync(CommandSubmission item, CancellationToken cancellationToken)
    {
        var entry = new CommandAuditEntry(
            item.Id,
            item.Source,
            item.Script,
            item.State.ToString(),
            item.CreatedAt,
            DateTimeOffset.UtcNow,
            item.Output ?? item.Error,
            item.ExitCode,
            item.PredefinedOperation);
        return auditStore.AppendAsync(entry, cancellationToken);
    }

    private static string CombineOutput(string standardOutput, string standardError) =>
        string.IsNullOrEmpty(standardError)
            ? standardOutput
            : $"{standardOutput}{Environment.NewLine}[stderr]{Environment.NewLine}{standardError}";
}
