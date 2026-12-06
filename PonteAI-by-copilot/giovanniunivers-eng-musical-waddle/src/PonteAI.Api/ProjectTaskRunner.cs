using System.Text;

namespace PonteAI.Api;

public enum ProjectProvider
{
    OpenRouter,
    HuggingFaceEndpoint
}

public sealed record ProjectTask(
    ProjectProvider Provider,
    string Model,
    string Instruction,
    string Directory,
    string? Endpoint = null);

public sealed class ProjectTaskRunner
{
    private readonly ChatCompletionsClient _chatClient;

    public ProjectTaskRunner(HttpClient? client = null, Func<string, string?>? secretProvider = null)
    {
        _chatClient = new ChatCompletionsClient(client, secretProvider);
    }

    public async Task<string> RunAsync(ProjectTask task, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(task);
        ChatCompletionsClient.ValidateModel(task.Model);
        ChatCompletionsClient.ValidatePrompt(task.Instruction);

        if (string.IsNullOrWhiteSpace(task.Directory) || !Path.IsPathFullyQualified(task.Directory))
        {
            throw new ArgumentException("Indicare il percorso assoluto di una cartella locale.");
        }

        var directory = Path.GetFullPath(task.Directory);
        if (OperatingSystem.IsWindows()
            && (directory.StartsWith(@"\\", StringComparison.Ordinal)
                || new DriveInfo(Path.GetPathRoot(directory)!).DriveType == DriveType.Network))
        {
            throw new ArgumentException("La cartella del progetto deve essere su un'unità locale.");
        }

        if (!System.IO.Directory.Exists(directory))
        {
            throw new DirectoryNotFoundException("Selezionare una cartella di progetto esistente.");
        }

        var (endpoint, keyName) = task.Provider switch
        {
            ProjectProvider.OpenRouter =>
                (new Uri("https://openrouter.ai/api/v1/chat/completions"), "OPENROUTER_API_KEY"),
            ProjectProvider.HuggingFaceEndpoint =>
                (ChatCompletionsClient.GetHuggingFaceEndpoint(task.Endpoint), "HF_TOKEN"),
            _ => throw new ArgumentOutOfRangeException(nameof(task), "Provider non riconosciuto.")
        };
        var content = await _chatClient.SendAsync(
            endpoint, _chatClient.ReadSecret(keyName), task.Model, task.Instruction,
            "Produci soltanto il contenuto di un documento Markdown per l'incarico. Non hai accesso al computer, a file o a strumenti.",
            "La risposta è incompleta, vuota o contiene richieste di strumenti; nessun file creato.", cancellationToken);

        var id = Guid.NewGuid().ToString("N");
        var output = Path.Combine(directory, $"POINT-{DateTime.UtcNow:yyyyMMdd-HHmmss}-{id}.md");
        var temporary = Path.Combine(directory, $".POINT-{id}.tmp");
        var createdTemporary = false;
        try
        {
            await using (var stream = new FileStream(
                temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None, 4096, useAsync: true))
            {
                createdTemporary = true;
                await using var writer = new StreamWriter(stream, new UTF8Encoding(false));
                await writer.WriteAsync(content.AsMemory(), cancellationToken);
                await writer.FlushAsync(cancellationToken);
            }

            cancellationToken.ThrowIfCancellationRequested();
            File.Move(temporary, output, overwrite: false);
            createdTemporary = false;
            return output;
        }
        finally
        {
            if (createdTemporary && File.Exists(temporary))
            {
                File.Delete(temporary);
            }
        }
    }
}
