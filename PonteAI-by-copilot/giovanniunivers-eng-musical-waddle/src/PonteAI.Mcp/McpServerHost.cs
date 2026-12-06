using System.Security.Cryptography;
using System.Text;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using PonteAI.Core.Commands;

namespace PonteAI.Mcp;

public sealed class McpServerHost : IAsyncDisposable
{
    private WebApplication? _application;
    private readonly int _port;

    public string Token { get; private set; } = string.Empty;
    public Uri Endpoint { get; }

    public McpServerHost(int port = 8765)
    {
        if (port is < 1 or > 65535)
        {
            throw new ArgumentOutOfRangeException(nameof(port));
        }

        _port = port;
        Endpoint = new Uri($"http://127.0.0.1:{port}/mcp");
    }

    public async Task StartAsync(CommandCoordinator coordinator, CancellationToken cancellationToken = default)
    {
        if (_application is not null)
        {
            return;
        }

        var configuredToken = Environment.GetEnvironmentVariable("PONTEAI_MCP_TOKEN");
        if (configuredToken is not null && configuredToken.Length < 32)
        {
            throw new InvalidOperationException("PONTEAI_MCP_TOKEN deve contenere almeno 32 caratteri.");
        }

        Token = string.IsNullOrWhiteSpace(configuredToken)
            ? Convert.ToBase64String(RandomNumberGenerator.GetBytes(32))
            : configuredToken;

        var builder = WebApplication.CreateSlimBuilder();
        builder.WebHost.UseUrls($"http://127.0.0.1:{_port}");
        builder.Services.AddSingleton(coordinator);
        builder.Services.AddSingleton<PowerShellTools>();
        builder.Services
            .AddMcpServer()
            .WithHttpTransport()
            .WithToolsFromAssembly();

        var app = builder.Build();
        app.Use(async (context, next) =>
        {
            if (context.Request.Path == "/health")
            {
                await next(context);
                return;
            }

            var suppliedToken = context.Request.Headers["Authorization"]
                .ToString()
                .Replace("Bearer ", string.Empty, StringComparison.OrdinalIgnoreCase);
            if (!TokensMatch(Token, suppliedToken))
            {
                context.Response.StatusCode = StatusCodes.Status401Unauthorized;
                await context.Response.WriteAsync("Autenticazione MCP non valida.", context.RequestAborted);
                return;
            }

            await next(context);
        });
        app.MapGet("/health", () => Results.Ok(new { status = "attivo" }));
        app.MapMcp("/mcp");
        await app.StartAsync(cancellationToken);
        _application = app;
    }

    public async ValueTask DisposeAsync()
    {
        if (_application is null)
        {
            return;
        }

        await _application.StopAsync();
        await _application.DisposeAsync();
        _application = null;
        Token = string.Empty;
    }

    private static bool TokensMatch(string expected, string supplied)
    {
        var expectedBytes = Encoding.UTF8.GetBytes(expected);
        var suppliedBytes = Encoding.UTF8.GetBytes(supplied);
        return expectedBytes.Length == suppliedBytes.Length
            && CryptographicOperations.FixedTimeEquals(expectedBytes, suppliedBytes);
    }
}
