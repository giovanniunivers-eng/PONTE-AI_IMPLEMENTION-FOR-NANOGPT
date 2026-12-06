using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

namespace PonteAI.Api;

internal sealed class ChatCompletionsClient(HttpClient? client, Func<string, string?>? secretProvider)
{
    private static readonly HttpClient DefaultClient = new(new SocketsHttpHandler { AllowAutoRedirect = false });
    private readonly HttpClient _client = client ?? DefaultClient;
    private readonly Func<string, string?> _secretProvider = secretProvider ?? Environment.GetEnvironmentVariable;

    public string ReadSecret(string keyName)
    {
        var secret = _secretProvider(keyName);
        if (string.IsNullOrWhiteSpace(secret))
        {
            throw new InvalidOperationException($"La variabile ambiente {keyName} non è impostata.");
        }
        if (secret.Length > 4096
            || secret.Any(c => !char.IsAsciiLetterOrDigit(c) && !"-._~+/=".Contains(c)))
        {
            throw new InvalidOperationException($"La variabile ambiente {keyName} contiene un formato di chiave non valido.");
        }

        return secret;
    }

    public static void ValidateModel(string model)
    {
        if (string.IsNullOrWhiteSpace(model) || model.Length > 300)
        {
            throw new ArgumentException("Indicare un modello valido.", nameof(model));
        }
    }

    public static void ValidatePrompt(string prompt)
    {
        if (string.IsNullOrWhiteSpace(prompt) || prompt.Length > 20_000)
        {
            throw new ArgumentException("L'incarico deve contenere da 1 a 20.000 caratteri.", nameof(prompt));
        }
    }

    public static Uri GetHuggingFaceEndpoint(string? value, bool allowRouter = false)
    {
        if (!Uri.TryCreate(value, UriKind.Absolute, out var uri)
            || uri.Scheme != Uri.UriSchemeHttps
            || uri.Port != 443
            || !string.IsNullOrEmpty(uri.UserInfo)
            || !string.IsNullOrEmpty(uri.Query)
            || !string.IsNullOrEmpty(uri.Fragment)
            || (uri.AbsolutePath is not ("/" or "/v1" or "/v1/")
                && (!allowRouter || uri.AbsolutePath != "/v1/chat/completions"))
            || (!uri.IdnHost.EndsWith(".endpoints.huggingface.cloud", StringComparison.OrdinalIgnoreCase)
                && (!allowRouter || !string.Equals(uri.IdnHost, "router.huggingface.co", StringComparison.OrdinalIgnoreCase))))
        {
            var host = allowRouter ? "l'URL HTTPS del Router ufficiale oppure di un endpoint Hugging Face dedicato"
                : "l'URL HTTPS di un endpoint Hugging Face dedicato";
            throw new ArgumentException($"Indicare {host} compatibile con Chat Completions.");
        }

        return new Uri(uri.GetLeftPart(UriPartial.Authority) + "/v1/chat/completions");
    }

    public async Task<string> SendAsync(
        Uri endpoint, string secret, string model, string prompt, string? systemInstruction,
        string incompleteResponseMessage, CancellationToken cancellationToken)
    {
        using var request = new HttpRequestMessage(HttpMethod.Post, endpoint);
        request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", secret);
        var userMessage = new { role = "user", content = prompt };
        var messages = systemInstruction is { } system
            ? new[] { new { role = "system", content = system }, userMessage }
            : new[] { userMessage };
        request.Content = new StringContent(JsonSerializer.Serialize(new
        {
            model = model.Trim(),
            messages,
            stream = false
        }), Encoding.UTF8, "application/json");

        using var response = await _client.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cancellationToken);
        if (!response.IsSuccessStatusCode)
        {
            throw new HttpRequestException($"Il provider ha risposto con codice HTTP {(int)response.StatusCode}.");
        }

        var payload = await ReadLimitedAsync(response.Content, cancellationToken);
        using var document = JsonDocument.Parse(payload);
        if (document.RootElement.ValueKind != JsonValueKind.Object
            || !document.RootElement.TryGetProperty("choices", out var choices)
            || choices.ValueKind != JsonValueKind.Array
            || choices.GetArrayLength() == 0)
        {
            throw new InvalidDataException("La risposta del provider non contiene una scelta valida.");
        }

        var choice = choices[0];
        if (choice.ValueKind != JsonValueKind.Object
            || !choice.TryGetProperty("finish_reason", out var reason)
            || reason.ValueKind != JsonValueKind.String
            || reason.GetString() != "stop"
            || !choice.TryGetProperty("message", out var message)
            || message.ValueKind != JsonValueKind.Object
            || (message.TryGetProperty("tool_calls", out var calls)
                && calls.ValueKind != JsonValueKind.Null
                && (calls.ValueKind != JsonValueKind.Array || calls.GetArrayLength() != 0))
            || (message.TryGetProperty("function_call", out var function) && function.ValueKind != JsonValueKind.Null)
            || !message.TryGetProperty("content", out var content)
            || content.ValueKind != JsonValueKind.String
            || string.IsNullOrWhiteSpace(content.GetString()))
        {
            throw new InvalidDataException(incompleteResponseMessage);
        }

        return content.GetString()!;
    }

    private static async Task<string> ReadLimitedAsync(HttpContent content, CancellationToken cancellationToken)
    {
        const int limit = 2_000_000;
        await using var stream = await content.ReadAsStreamAsync(cancellationToken);
        using var reader = new StreamReader(stream, Encoding.UTF8);
        var text = new StringBuilder();
        var buffer = new char[4096];
        int count;
        while ((count = await reader.ReadAsync(buffer.AsMemory(), cancellationToken)) > 0)
        {
            if (text.Length + count > limit)
            {
                throw new InvalidDataException("La risposta del provider supera il limite consentito.");
            }

            text.Append(buffer, 0, count);
        }

        return text.ToString();
    }
}
