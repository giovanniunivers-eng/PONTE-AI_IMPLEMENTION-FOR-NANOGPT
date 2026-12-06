using System.Text.Json;

namespace PonteAI.Agents;

public static class ClientConfiguration
{
    public static string CreateMcpSnippet(Uri endpoint, string token, string clientName)
    {
        var server = new
        {
            type = "http",
            url = endpoint.ToString(),
            headers = new Dictionary<string, string> { ["Authorization"] = $"Bearer {token}" }
        };
        var root = new Dictionary<string, object>
        {
            ["mcpServers"] = new Dictionary<string, object> { ["ponteai"] = server }
        };
        return JsonSerializer.Serialize(root, new JsonSerializerOptions { WriteIndented = true });
    }
}
