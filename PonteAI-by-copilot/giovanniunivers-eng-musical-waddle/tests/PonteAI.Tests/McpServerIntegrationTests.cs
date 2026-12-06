using System.Net;
using System.Net.Sockets;
using ModelContextProtocol.Client;
using PonteAI.Core.Commands;
using PonteAI.Mcp;
using Xunit;

namespace PonteAI.Tests;

public sealed class McpServerIntegrationTests
{
    [Fact]
    public async Task McpListsToolsAndQueuesPowerShellForApproval()
    {
        using var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        var port = ((IPEndPoint)listener.LocalEndpoint).Port;
        listener.Stop();

        var audit = new FakeAuditStore();
        var executor = new FakeExecutor();
        var coordinator = new CommandCoordinator(new DefaultCommandPolicy(), executor, audit);
        await coordinator.InitializeAsync();
        await using var server = new McpServerHost(port);
        await server.StartAsync(coordinator);

        var transport = new HttpClientTransport(new HttpClientTransportOptions
        {
            Endpoint = server.Endpoint,
            TransportMode = HttpTransportMode.StreamableHttp,
            AdditionalHeaders = new Dictionary<string, string>
            {
                ["Authorization"] = $"Bearer {server.Token}"
            }
        });
        await using var client = await McpClient.CreateAsync(transport);
        var tools = await client.ListToolsAsync();

        Assert.Contains(tools, tool => tool.Name == "run_powershell");
        Assert.Contains(tools, tool => tool.Name == "get_command_status");
        Assert.Contains(tools, tool => tool.Name == "list_pending_approvals");

        var call = await client.CallToolAsync(
            "run_powershell",
            new Dictionary<string, object?> { ["script"] = "Get-Location" });

        Assert.NotEmpty(call.Content);
        var queued = Assert.Single(coordinator.GetPending());
        Assert.Equal("Get-Location", queued.Script);
        Assert.Equal(CommandState.PendingApproval, queued.State);
        Assert.False(executor.WasCalled);
    }

    private sealed class FakeExecutor : IPowerShellExecutor
    {
        public bool WasCalled { get; private set; }

        public Task<PowerShellResult> ExecuteAsync(
            string script,
            TimeSpan timeout,
            CancellationToken cancellationToken)
        {
            WasCalled = true;
            return Task.FromResult(new PowerShellResult(string.Empty, string.Empty, 0));
        }
    }

    private sealed class FakeAuditStore : IAuditStore
    {
        public Task InitializeAsync(CancellationToken cancellationToken) => Task.CompletedTask;

        public Task AppendAsync(CommandAuditEntry entry, CancellationToken cancellationToken) => Task.CompletedTask;

        public Task<IReadOnlyList<CommandAuditEntry>> GetRecentAsync(
            int count,
            CancellationToken cancellationToken) =>
            Task.FromResult<IReadOnlyList<CommandAuditEntry>>([]);

        public Task<IReadOnlyList<CommandAuditEntry>> GetPendingAsync(CancellationToken cancellationToken) =>
            Task.FromResult<IReadOnlyList<CommandAuditEntry>>([]);
    }
}
