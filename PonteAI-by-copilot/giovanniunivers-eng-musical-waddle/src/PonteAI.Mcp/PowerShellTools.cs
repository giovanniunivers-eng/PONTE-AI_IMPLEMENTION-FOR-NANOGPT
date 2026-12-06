using System.ComponentModel;
using ModelContextProtocol.Server;
using PonteAI.Core.Commands;

namespace PonteAI.Mcp;

[McpServerToolType]
public sealed class PowerShellTools(CommandCoordinator coordinator)
{
    [McpServerTool(Name = "run_powershell"), Description("Accoda un comando PowerShell per approvazione umana. Non lo esegue automaticamente.")]
    public Task<CommandSubmission> RunPowerShell(
        [Description("Script PowerShell da proporre all'utente")] string script,
        CancellationToken cancellationToken = default) =>
        coordinator.SubmitAsync("MCP desktop", script, cancellationToken);

    [McpServerTool(Name = "get_command_status"), Description("Restituisce stato e risultato della richiesta PowerShell indicata.")]
    public CommandSubmission? GetCommandStatus(
        [Description("Identificativo della richiesta")] string requestId)
    {
        return Guid.TryParse(requestId, out var id) ? coordinator.Get(id) : null;
    }

    [McpServerTool(Name = "list_pending_approvals"), Description("Elenca le richieste PowerShell in attesa di approvazione nell'app PonteAI.")]
    public IReadOnlyList<CommandSubmission> ListPendingApprovals() => coordinator.GetPending();
}
