using System.Text.RegularExpressions;

namespace PonteAI.Core.Commands;

public sealed partial class DefaultCommandPolicy : ICommandPolicy
{
    [GeneratedRegex(@"(?im)(^|[;&|]\s*)(Remove-Item|ri|del|erase|Format-Volume|Clear-Disk|Stop-Computer|Restart-Computer|Set-ExecutionPolicy|Invoke-Expression|iex)\b|Start-Process\b[^\r\n]*-Verb\s+RunAs", RegexOptions.CultureInvariant)]
    private static partial Regex BlockedCommands();

    public void Validate(string script)
    {
        if (string.IsNullOrWhiteSpace(script))
        {
            throw new ArgumentException("Il comando PowerShell non può essere vuoto.", nameof(script));
        }

        if (script.Length > 16_000)
        {
            throw new ArgumentException("Il comando supera il limite di 16.000 caratteri.", nameof(script));
        }

        if (BlockedCommands().IsMatch(script))
        {
            throw new InvalidOperationException("Il comando include un'operazione bloccata dalla policy locale.");
        }
    }
}
