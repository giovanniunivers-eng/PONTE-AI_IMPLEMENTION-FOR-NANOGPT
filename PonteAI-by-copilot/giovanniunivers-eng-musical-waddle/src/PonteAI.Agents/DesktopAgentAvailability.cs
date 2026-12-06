namespace PonteAI.Agents;

public sealed record DesktopAgentStatus(string Name, bool FoundOnPath, string Limitation);

public static class DesktopAgentAvailability
{
    public static DesktopAgentStatus Get(string name)
    {
        var executable = name.ToLowerInvariant() switch
        {
            "copilot" => "copilot",
            "codex" => "codex",
            _ => throw new ArgumentOutOfRangeException(nameof(name))
        };
        var directories = (Environment.GetEnvironmentVariable("PATH") ?? string.Empty)
            .Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        var extensions = OperatingSystem.IsWindows()
            ? new[] { ".exe", ".cmd", ".ps1", ".bat" }
            : new[] { string.Empty };
        var found = directories.Any(directory => extensions.Any(extension =>
            File.Exists(Path.Combine(directory, executable + extension))));
        return new DesktopAgentStatus(
            executable,
            found,
            "Avvio disabilitato: non è verificata una modalità che garantisca assenza di strumenti e accesso ai file dell'utente.");
    }
}
