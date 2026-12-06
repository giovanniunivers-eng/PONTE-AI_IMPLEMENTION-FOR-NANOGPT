using System.Diagnostics;
using System.Text;
using PonteAI.Api;
using PonteAI.Cli;
using Xunit;

namespace PonteAI.Tests;

public sealed class ProjectCliTests
{
    [Theory]
    [InlineData("progetto --provider openrouter --provider huggingface")]
    [InlineData("progetto --provider openrouter --modello m --cartella C:\\test --incarico x --endpoint https://example.com")]
    [InlineData("progetto --provider openrouter --opzione sconosciuta")]
    public async Task InvalidOptionsAreRejectedBeforeAnyRequest(string arguments)
    {
        using var handler = new RejectRequests();
        using var client = new HttpClient(handler);
        using var output = new StringWriter();
        using var error = new StringWriter();

        var result = await ProjectCli.RunAsync(
            arguments.Split(' '), new ProjectTaskRunner(client, _ => "token-fittizio"), output, error);

        Assert.Equal(2, result);
        Assert.NotEmpty(error.ToString());
        Assert.Equal(0, handler.RequestCount);
    }

    [Theory]
    [InlineData("copilot")]
    [InlineData("codex")]
    public async Task DesktopAgentIsRefusedWithoutStartingAProcess(string provider)
    {
        using var handler = new RejectRequests();
        using var client = new HttpClient(handler);
        var runner = new ProjectTaskRunner(client, _ => "token-fittizio");
        using var output = new StringWriter();
        using var error = new StringWriter();

        var result = await ProjectCli.RunAsync(
            ["progetto", "--provider", provider], runner, output, error);

        Assert.Equal(3, result);
        Assert.Contains("Avvio disabilitato", error.ToString());
        Assert.Equal(0, handler.RequestCount);
    }

    [Theory]
    [InlineData("openrouter")]
    [InlineData("huggingface")]
    public async Task PowerShellInvokesActualCliHandlerWithLocalTransport(string provider)
    {
        var root = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", ".."));
        var dotnet = Path.Combine(root, ".tools", "dotnet", "dotnet.exe");
        var host = Path.Combine(root, "tests", "PonteAI.Cli.TestHost", "bin", "Debug", "net10.0-windows", "PonteAI.Cli.TestHost.dll");
        Assert.True(File.Exists(dotnet));
        Assert.True(File.Exists(host));
        var directory = Path.Combine(Path.GetTempPath(), $"point-cli-test-{Guid.NewGuid():N}");
        Directory.CreateDirectory(directory);
        try
        {
            static string Quote(string value) => $"'{value.Replace("'", "''", StringComparison.Ordinal)}'";
            var endpoint = provider == "huggingface"
                ? " --endpoint 'https://fixture.eu-west-1.aws.endpoints.huggingface.cloud'"
                : string.Empty;
            var script =
                $"$env:DOTNET_ROOT={Quote(Path.GetDirectoryName(dotnet)!)}; " +
                $"& {Quote(dotnet)} {Quote(host)} progetto --provider {provider} " +
                $"--modello 'modello-test' --cartella {Quote(directory)} " +
                $"--incarico 'Incarico sintetico'{endpoint}; exit $LASTEXITCODE";
            var start = new ProcessStartInfo("powershell.exe")
            {
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                CreateNoWindow = true,
                StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8
            };
            start.ArgumentList.Add("-NoProfile");
            start.ArgumentList.Add("-NonInteractive");
            start.ArgumentList.Add("-Command");
            start.ArgumentList.Add(script);
            using var process = Process.Start(start) ?? throw new InvalidOperationException("PowerShell non avviato.");
            var stdout = process.StandardOutput.ReadToEndAsync();
            var stderr = process.StandardError.ReadToEndAsync();
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(30));
            try
            {
                await process.WaitForExitAsync(timeout.Token);
            }
            catch (OperationCanceledException)
            {
                process.Kill(entireProcessTree: true);
                throw;
            }

            var result = await stdout;
            var errors = await stderr;
            Assert.True(process.ExitCode == 0, $"CLI di prova fallita: {errors}");
            var file = Assert.Single(Directory.GetFiles(directory));
            Assert.Equal(file, result.Trim());
            Assert.Equal("# Prova locale\nDocumento sintetico.", await File.ReadAllTextAsync(file));
        }
        finally
        {
            foreach (var file in Directory.GetFiles(directory))
            {
                File.Delete(file);
            }

            Directory.Delete(directory);
        }
    }

    private sealed class RejectRequests : HttpMessageHandler
    {
        public int RequestCount { get; private set; }

        protected override Task<HttpResponseMessage> SendAsync(
            HttpRequestMessage request, CancellationToken cancellationToken)
        {
            RequestCount++;
            throw new InvalidOperationException("Non deve essere inviata alcuna richiesta.");
        }
    }
}
