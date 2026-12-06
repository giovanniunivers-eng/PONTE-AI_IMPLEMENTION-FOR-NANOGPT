using System.Text.Json;

namespace PonteAI.Api;

public sealed class HuggingFaceWorkflowClient(HttpClient? client = null, Func<string, string?>? secretProvider = null)
{
    public const string DefaultEndpoint = "https://router.huggingface.co/v1";
    public const string DefaultModel = "Qwen/Qwen3-235B-A22B-Instruct-2507";
    private static readonly HashSet<string> ManagedEmbeddingNames = new(StringComparer.OrdinalIgnoreCase)
    {
        "qwen3-embedding-0-6b-gguf-yll",
        "oi-embeddinggemma-2",
        "Qwen/Qwen3-Embedding-0.6B-GGUF",
        "google/embeddinggemma-2"
    };

    private readonly ChatCompletionsClient _chatClient = new(client, secretProvider);

    public void ValidateConfiguration(string endpoint, string model)
    {
        GetChatEndpoint(endpoint, model);
        _chatClient.ReadSecret("HF_TOKEN");
    }

    public async Task<string> SendAsync(
        string endpoint, string model, string prompt, CancellationToken cancellationToken = default)
    {
        cancellationToken.ThrowIfCancellationRequested();
        ChatCompletionsClient.ValidatePrompt(prompt);
        var url = GetChatEndpoint(endpoint, model);
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        timeout.CancelAfter(TimeSpan.FromSeconds(100));
        try
        {
            return await _chatClient.SendAsync(url, _chatClient.ReadSecret("HF_TOKEN"), model, prompt, null,
                "Hugging Face ha restituito una risposta vuota, incompleta o con richieste di strumenti.",
                timeout.Token);
        }
        catch (OperationCanceledException ex) when (!cancellationToken.IsCancellationRequested && timeout.IsCancellationRequested)
        {
            throw new TimeoutException("Hugging Face non ha completato la risposta entro 100 secondi.", ex);
        }
    }

    private static Uri GetChatEndpoint(string value, string model)
    {
        ChatCompletionsClient.ValidateModel(model);
        var endpoint = ChatCompletionsClient.GetHuggingFaceEndpoint(value, allowRouter: true);
        var modelName = model.Trim().Split(':', 2)[0];
        var endpointName = endpoint.IdnHost.Split('.', 2)[0];
        if (ManagedEmbeddingNames.Contains(modelName) || ManagedEmbeddingNames.Contains(endpointName)
            || (endpoint.IdnHost != "router.huggingface.co" && IsConfiguredEmbeddingEndpoint(endpoint, modelName, endpointName)))
        {
            throw new ArgumentException("L'endpoint o il modello scelto produce vettori. Scegliere un modello Hugging Face conversazionale.");
        }

        return endpoint;
    }

    private static bool IsConfiguredEmbeddingEndpoint(Uri endpoint, string model, string endpointName)
    {
        var profile = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        var configPath = Path.Combine(profile, ".openinterpreter", "hf_endpoints.json");
        if (!File.Exists(configPath))
        {
            return false;
        }

        using var config = File.OpenRead(configPath);
        using var json = JsonDocument.Parse(config);
        if (json.RootElement.ValueKind != JsonValueKind.Object
            || !json.RootElement.TryGetProperty("endpoints", out var endpoints)
            || endpoints.ValueKind != JsonValueKind.Object)
        {
            throw new InvalidDataException("Il file locale degli endpoint Hugging Face contiene una configurazione non valida.");
        }

        foreach (var role in new[] { "embedding", "multimodal" })
        {
            if (!endpoints.TryGetProperty(role, out var entry) || entry.ValueKind != JsonValueKind.Object)
            {
                continue;
            }

            var configuredName = GetString(entry, "name");
            if (string.Equals(model, configuredName, StringComparison.OrdinalIgnoreCase)
                || string.Equals(endpointName, configuredName, StringComparison.OrdinalIgnoreCase)
                || string.Equals(model, GetString(entry, "model"), StringComparison.OrdinalIgnoreCase)
                || (Uri.TryCreate(GetString(entry, "url"), UriKind.Absolute, out var configuredUrl)
                    && string.Equals(endpoint.IdnHost, configuredUrl.IdnHost, StringComparison.OrdinalIgnoreCase)))
            {
                return true;
            }
        }

        return false;
    }

    private static string? GetString(JsonElement entry, string name) =>
        entry.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String ? value.GetString() : null;
}
