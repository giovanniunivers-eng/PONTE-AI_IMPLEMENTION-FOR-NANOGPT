using System.Collections.Concurrent;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using PonteAI.Core.Commands;

namespace PonteAI.Api;

public enum ApiProvider
{
    HuggingFace,
    OpenRouter
}

public sealed record ApiChatReply(string Text, IReadOnlyList<Guid> PendingCommandIds);

public sealed class ApiChatClient(CommandCoordinator coordinator, HttpClient? httpClient = null)
{
    private static readonly HttpClient SharedClient = new();
    private readonly HttpClient _httpClient = httpClient ?? SharedClient;
    private readonly ConcurrentDictionary<string, Conversation> _conversations = new(StringComparer.Ordinal);

    public async Task<ApiChatReply> AskAsync(
        ApiProvider provider,
        string model,
        string prompt,
        CancellationToken cancellationToken = default)
    {
        var (endpoint, keyName) = provider switch
        {
            ApiProvider.HuggingFace => ("https://router.huggingface.co/v1/chat/completions", "HF_TOKEN"),
            ApiProvider.OpenRouter => ("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY"),
            _ => throw new ArgumentOutOfRangeException(nameof(provider))
        };
        var apiKey = Environment.GetEnvironmentVariable(keyName);
        if (string.IsNullOrWhiteSpace(apiKey))
        {
            throw new InvalidOperationException($"La variabile ambiente {keyName} non è impostata.");
        }

        if (string.IsNullOrWhiteSpace(model))
        {
            throw new ArgumentException("Indicare il modello API da usare.", nameof(model));
        }

        if (string.IsNullOrWhiteSpace(prompt))
        {
            throw new ArgumentException("Il messaggio non può essere vuoto.", nameof(prompt));
        }

        var conversation = _conversations.GetOrAdd($"{provider}:{model}", _ => new Conversation());
        await conversation.Gate.WaitAsync(cancellationToken);
        try
        {
            using var request = new HttpRequestMessage(HttpMethod.Post, endpoint);
            request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", apiKey);
            var messages = conversation.Messages.Append(new { role = "user", content = prompt }).ToArray();
            request.Content = new StringContent(
                JsonSerializer.Serialize(new
                {
                    model,
                    messages,
                    tools = new[]
                    {
                        new
                        {
                            type = "function",
                            function = new
                            {
                                name = "run_powershell",
                                description = "Propone uno script PowerShell. L'app PonteAI richiederà approvazione umana prima di eseguirlo.",
                                parameters = new
                                {
                                    type = "object",
                                    properties = new { script = new { type = "string", description = "Script da proporre all'utente" } },
                                    required = new[] { "script" }
                                }
                            }
                        }
                    },
                    tool_choice = "auto"
                }),
                Encoding.UTF8,
                "application/json");

            using var response = await _httpClient.SendAsync(request, cancellationToken);
            var payload = await response.Content.ReadAsStringAsync(cancellationToken);
            if (!response.IsSuccessStatusCode)
            {
                var detail = payload.Length > 2_000 ? payload[..2_000] : payload;
                throw new HttpRequestException($"Il provider API ha risposto {(int)response.StatusCode}: {detail}");
            }

            using var document = JsonDocument.Parse(payload);
            var message = document.RootElement.GetProperty("choices")[0].GetProperty("message");
            var text = message.TryGetProperty("content", out var content)
                && content.ValueKind == JsonValueKind.String
                    ? content.GetString() ?? string.Empty
                    : string.Empty;
            var pendingIds = new List<Guid>();

            if (message.TryGetProperty("tool_calls", out var toolCalls)
                && toolCalls.ValueKind == JsonValueKind.Array)
            {
                foreach (var toolCall in toolCalls.EnumerateArray())
                {
                    var function = toolCall.GetProperty("function");
                    if (!string.Equals(function.GetProperty("name").GetString(), "run_powershell", StringComparison.Ordinal))
                    {
                        continue;
                    }

                    using var arguments = JsonDocument.Parse(function.GetProperty("arguments").GetString() ?? "{}");
                    var script = arguments.RootElement.GetProperty("script").GetString()
                        ?? throw new JsonException("La tool call non contiene uno script.");
                    var submission = await coordinator.SubmitAsync($"API {provider}", script, cancellationToken);
                    pendingIds.Add(submission.Id);
                }
            }

            if (pendingIds.Count == 0)
            {
                var match = Regex.Match(text, @"```ponte-ps\s*(.*?)```", RegexOptions.Singleline | RegexOptions.IgnoreCase);
                if (match.Success)
                {
                    var submission = await coordinator.SubmitAsync($"API {provider}", match.Groups[1].Value, cancellationToken);
                    pendingIds.Add(submission.Id);
                }
            }

            conversation.Messages.Add(new { role = "user", content = prompt });
            conversation.Messages.Add(new { role = "assistant", content = text });
            if (pendingIds.Count > 0)
            {
                conversation.Messages.Add(new
                {
                    role = "assistant",
                    content = $"Richieste PowerShell accodate per approvazione umana: {string.Join(", ", pendingIds)}."
                });
            }

            return new ApiChatReply(text, pendingIds);
        }
        finally
        {
            conversation.Gate.Release();
        }
    }

    private sealed class Conversation
    {
        public SemaphoreSlim Gate { get; } = new(1, 1);
        public List<object> Messages { get; } = [];
    }
}
