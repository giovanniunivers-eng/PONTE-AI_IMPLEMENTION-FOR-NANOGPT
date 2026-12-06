using System.Net;
using System.Text;
using PonteAI.Api;
using Xunit;

namespace PonteAI.Tests;

public sealed class ProjectTaskRunnerTests
{
    [Theory]
    [InlineData("{\"choices\":[{\"finish_reason\":\"length\",\"message\":{\"content\":\"parziale\"}}]}")]
    [InlineData("{\"choices\":[{\"finish_reason\":\"stop\",\"message\":{\"content\":\"testo\",\"tool_calls\":[{\"id\":\"1\"}]}}]}")]
    [InlineData("{\"choices\":[{\"finish_reason\":\"stop\",\"message\":{\"content\":\"\"}}]}")]
    public async Task IncompleteOrToolResponseDoesNotCreateFile(string payload)
    {
        var directory = CreateDirectory();
        try
        {
            using var handler = new FakeHandler(HttpStatusCode.OK, payload);
            using var client = new HttpClient(handler);
            var runner = new ProjectTaskRunner(client, _ => "token-fittizio");

            await Assert.ThrowsAsync<InvalidDataException>(() => runner.RunAsync(
                new ProjectTask(ProjectProvider.OpenRouter, "modello", "incarico", directory)));
            Assert.Empty(Directory.GetFiles(directory));
        }
        finally
        {
            Directory.Delete(directory);
        }
    }

    [Theory]
    [InlineData("http://fixture.endpoints.huggingface.cloud/")]
    [InlineData("https://fixture.endpoints.huggingface.cloud.evil.example/")]
    [InlineData("https://user@fixture.endpoints.huggingface.cloud/")]
    [InlineData("https://fixture.endpoints.huggingface.cloud/?key=secret")]
    [InlineData("https://fixture.endpoints.huggingface.cloud:444/")]
    public async Task InvalidEndpointDoesNotSendARequest(string endpoint)
    {
        var directory = CreateDirectory();
        try
        {
            using var handler = new FakeHandler(HttpStatusCode.OK, "{}");
            using var client = new HttpClient(handler);
            var runner = new ProjectTaskRunner(client, _ => "token-fittizio");

            await Assert.ThrowsAsync<ArgumentException>(() => runner.RunAsync(
                new ProjectTask(ProjectProvider.HuggingFaceEndpoint, "tgi", "incarico", directory, endpoint)));
            Assert.Equal(0, handler.RequestCount);
            Assert.Empty(Directory.GetFiles(directory));
        }
        finally
        {
            Directory.Delete(directory);
        }
    }

    [Fact]
    public async Task InvalidSecretIsNotDisclosedOrSent()
    {
        var directory = CreateDirectory();
        try
        {
            using var handler = new FakeHandler(HttpStatusCode.OK, "{}");
            using var client = new HttpClient(handler);
            var runner = new ProjectTaskRunner(client, _ => "secret non valido");

            var error = await Assert.ThrowsAsync<InvalidOperationException>(() => runner.RunAsync(
                new ProjectTask(ProjectProvider.OpenRouter, "modello", "incarico", directory)));
            Assert.DoesNotContain("secret non valido", error.Message);
            Assert.Equal(0, handler.RequestCount);
        }
        finally
        {
            Directory.Delete(directory);
        }
    }

    [Theory]
    [InlineData("cartella-relativa")]
    [InlineData(@"\\server-non-valido\cartella")]
    public async Task NonLocalDirectoryDoesNotSendARequest(string directory)
    {
        using var handler = new FakeHandler(HttpStatusCode.OK, "{}");
        using var client = new HttpClient(handler);
        var runner = new ProjectTaskRunner(client, _ => "token-fittizio");

        await Assert.ThrowsAsync<ArgumentException>(() => runner.RunAsync(
            new ProjectTask(ProjectProvider.OpenRouter, "modello", "incarico", directory)));
        Assert.Equal(0, handler.RequestCount);
    }

    private static string CreateDirectory()
    {
        var directory = Path.Combine(Path.GetTempPath(), $"point-task-{Guid.NewGuid():N}");
        Directory.CreateDirectory(directory);
        return directory;
    }

    private sealed class FakeHandler(HttpStatusCode status, string payload) : HttpMessageHandler
    {
        public int RequestCount { get; private set; }

        protected override Task<HttpResponseMessage> SendAsync(
            HttpRequestMessage request, CancellationToken cancellationToken)
        {
            RequestCount++;
            return Task.FromResult(new HttpResponseMessage(status)
            {
                Content = new StringContent(payload, Encoding.UTF8, "application/json")
            });
        }
    }
}
