using System.Security.Cryptography;
using System.Text;

namespace PonteAI.Core.Commands;

public sealed class SessionPowerShellProcedure
{
    private const int MaximumFileBytes = 256 * 1024;
    private readonly string[] _arguments;
    private readonly byte[] _hash;
    private readonly int _length;
    private readonly string _executable;

    private SessionPowerShellProcedure(
        string filePath, string preview, string[] arguments, byte[] hash, int length, string executable)
    {
        FilePath = filePath;
        Preview = preview;
        _arguments = arguments;
        _hash = hash;
        _length = length;
        _executable = executable;
    }

    public string FilePath { get; }
    public string Preview { get; }

    public static async Task<SessionPowerShellProcedure> LoadAsync(
        string path, IReadOnlyList<string> arguments, CancellationToken cancellationToken = default)
    {
        cancellationToken.ThrowIfCancellationRequested();
        ArgumentNullException.ThrowIfNull(arguments);
        if (string.IsNullOrWhiteSpace(path) || !Path.IsPathFullyQualified(path))
        {
            throw new ArgumentException("Selezionare un file PowerShell locale con percorso assoluto.", nameof(path));
        }
        var fullPath = Path.GetFullPath(path);
        if (!string.Equals(Path.GetExtension(fullPath), ".ps1", StringComparison.OrdinalIgnoreCase)
            || (OperatingSystem.IsWindows() && (fullPath.StartsWith(@"\\", StringComparison.Ordinal)
                || new DriveInfo(Path.GetPathRoot(fullPath)!).DriveType == DriveType.Network)))
        {
            throw new ArgumentException("Selezionare un file .ps1 su un'unità locale.", nameof(path));
        }
        var argumentList = arguments.ToArray();
        if (argumentList.Length > 32 || argumentList.Any(argument => argument is null || argument.Contains('\0'))
            || argumentList.Sum(argument => (long)argument.Length) > 8_000)
        {
            throw new ArgumentException("Usare fino a 32 argomenti, per un totale massimo di 8.000 caratteri.", nameof(arguments));
        }

        var executable = PowerShellExecutor.GetExecutable();
        await using var stream = OpenLocalScript(fullPath);
        if (stream.Length is <= 0 or > MaximumFileBytes)
        {
            throw new InvalidDataException("La procedura deve contenere uno script visibile di massimo 256 KiB.");
        }

        var bytes = new byte[(int)stream.Length];
        await stream.ReadExactlyAsync(bytes, cancellationToken).ConfigureAwait(false);
        using var reader = new StreamReader(new MemoryStream(bytes), GetScriptEncoding(executable));
        var preview = await reader.ReadToEndAsync(cancellationToken).ConfigureAwait(false);
        if (string.IsNullOrWhiteSpace(preview) || preview.Contains('\0'))
        {
            throw new InvalidDataException("Il file selezionato deve contenere codice PowerShell in formato testo.");
        }

        return new SessionPowerShellProcedure(fullPath, preview, argumentList, SHA256.HashData(bytes), bytes.Length, executable);
    }

    public async Task<int> ExecuteAsync(TimeSpan timeout, CancellationToken cancellationToken = default)
    {
        cancellationToken.ThrowIfCancellationRequested();
        // Deny writes and deletion until the launched PowerShell has finished using the file.
        await using var stream = OpenLocalScript(FilePath);
        var actualHash = stream.Length == _length
            ? await SHA256.HashDataAsync(stream, cancellationToken).ConfigureAwait(false)
            : null;
        if (actualHash is null || !CryptographicOperations.FixedTimeEquals(_hash, actualHash))
        {
            throw new InvalidOperationException("Il file .ps1 è cambiato. Ricaricare la procedura e verificarne l'anteprima.");
        }

        var startInfo = VisiblePowerShell.CreateNonInteractiveStartInfo(_executable, Path.GetDirectoryName(FilePath)!);
        startInfo.ArgumentList.Add("-File");
        startInfo.ArgumentList.Add(FilePath);
        foreach (var argument in _arguments)
        {
            startInfo.ArgumentList.Add(argument);
        }
        return await VisiblePowerShell.RunAsync(startInfo, timeout, cancellationToken).ConfigureAwait(false);
    }

    private static FileStream OpenLocalScript(string path)
    {
        for (var component = path; component is not null; component = Path.GetDirectoryName(component))
        {
            if ((File.GetAttributes(component) & FileAttributes.ReparsePoint) != 0)
            {
                throw new IOException("Scegliere uno script locale senza collegamenti simbolici nel percorso.");
            }
        }

        return new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read, 4096, useAsync: true);
    }

    private static Encoding GetScriptEncoding(string executable)
    {
        // Windows PowerShell reads files without a BOM in the system ANSI code page.
        if (OperatingSystem.IsWindows()
            && string.Equals(Path.GetFileNameWithoutExtension(executable), "powershell", StringComparison.OrdinalIgnoreCase))
        {
            return CodePagesEncodingProvider.Instance.GetEncoding(0) ?? new UTF8Encoding(false, true);
        }
        return new UTF8Encoding(false, true);
    }
}
