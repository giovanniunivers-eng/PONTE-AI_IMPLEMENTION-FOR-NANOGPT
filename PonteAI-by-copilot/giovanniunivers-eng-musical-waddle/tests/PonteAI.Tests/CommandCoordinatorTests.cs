using PonteAI.Core.Commands;
using Xunit;

namespace PonteAI.Tests;

public sealed class CommandCoordinatorTests
{
    [Fact]
    public async Task SubmittedCommandWaitsForExplicitApproval()
    {
        var executor = new FakeExecutor();
        var coordinator = CreateCoordinator(executor);

        var submitted = await coordinator.SubmitAsync("test", "Get-ChildItem");

        Assert.Equal(CommandState.PendingApproval, submitted.State);
        Assert.Single(coordinator.GetPending());
        Assert.False(executor.WasCalled);
    }

    [Fact]
    public async Task ApprovalExecutesAndRecordsCommandResult()
    {
        var executor = new FakeExecutor();
        var audit = new FakeAuditStore();
        var coordinator = CreateCoordinator(executor, audit);
        var submitted = await coordinator.SubmitAsync("test", "Get-Location");

        var result = await coordinator.ApproveAsync(submitted.Id);

        Assert.Equal(CommandState.Completed, result.State);
        Assert.Equal("directory", result.Output);
        Assert.True(executor.WasCalled);
        Assert.Contains(audit.Entries, entry => entry.Decision == nameof(CommandState.Completed));
    }

    [Fact]
    public async Task BlockedCommandNeverEntersApprovalQueue()
    {
        var coordinator = CreateCoordinator(new FakeExecutor());

        await Assert.ThrowsAsync<InvalidOperationException>(
            () => coordinator.SubmitAsync("test", "Remove-Item C:\\temp"));

        Assert.Empty(coordinator.GetPending());
    }

    private static CommandCoordinator CreateCoordinator(
        FakeExecutor executor,
        FakeAuditStore? audit = null) =>
        new(new DefaultCommandPolicy(), executor, audit ?? new FakeAuditStore());

    private sealed class FakeExecutor : IPowerShellExecutor
    {
        public bool WasCalled { get; private set; }

        public Task<PowerShellResult> ExecuteAsync(
            string script,
            TimeSpan timeout,
            CancellationToken cancellationToken)
        {
            WasCalled = true;
            return Task.FromResult(new PowerShellResult("directory", string.Empty, 0));
        }
    }

    private sealed class FakeAuditStore : IAuditStore
    {
        public List<CommandAuditEntry> Entries { get; } = [];

        public Task InitializeAsync(CancellationToken cancellationToken) => Task.CompletedTask;

        public Task AppendAsync(CommandAuditEntry entry, CancellationToken cancellationToken)
        {
            Entries.Add(entry);
            return Task.CompletedTask;
        }

        public Task<IReadOnlyList<CommandAuditEntry>> GetRecentAsync(
            int count,
            CancellationToken cancellationToken) =>
            Task.FromResult<IReadOnlyList<CommandAuditEntry>>(Entries.Take(count).ToArray());

        public Task<IReadOnlyList<CommandAuditEntry>> GetPendingAsync(CancellationToken cancellationToken) =>
            Task.FromResult<IReadOnlyList<CommandAuditEntry>>(
                Entries.Where(entry => entry.Decision == nameof(CommandState.PendingApproval)).ToArray());
    }
}
