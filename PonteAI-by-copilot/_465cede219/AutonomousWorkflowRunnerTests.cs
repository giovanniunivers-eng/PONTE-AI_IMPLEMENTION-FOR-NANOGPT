using PonteAI.Api;
using Xunit;

namespace PonteAI.Tests;

public sealed class AutonomousWorkflowRunnerTests
{
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task CompletesAllStagesAndPreservesUserTaskAndProviderHandoffs(bool useLocalProcedure)
    {
        var runner = new AutonomousWorkflowRunner();
        var calls = new List<string>();
        var steps = new List<AutonomousWorkflowProgress>();

        Task<string> Gemini(string message, CancellationToken _)
        {
            if (calls.Count == (useLocalProcedure ? 1 : 0))
            {
                Assert.Contains("incarico fittizio", message);
                Assert.Equal(useLocalProcedure, message.Contains("solo dati di riferimento", StringComparison.Ordinal));
                Assert.Equal(useLocalProcedure, message.Contains("riepilogo locale", StringComparison.Ordinal));
                calls.Add("bozza");
                return Task.FromResult("bozza di Gemini");
            }

            Assert.Contains("correzioni Hugging Face", message);
            Assert.DoesNotContain("riepilogo locale", message);
            calls.Add("risultato");
            return Task.FromResult("risultato finale");
        }

        Task<string> HuggingFace(string message, CancellationToken _)
        {
            Assert.Contains("incarico fittizio", message);
            Assert.Contains("bozza di Gemini", message);
            Assert.Contains("estratto utile", message);
            Assert.Equal(useLocalProcedure, message.Contains("riepilogo locale", StringComparison.Ordinal));
            calls.Add("verifica");
            return Task.FromResult("correzioni Hugging Face");
        }

        Task<string> Retrieve(string query, CancellationToken _)
        {
            Assert.Equal("incarico fittizio", query);
            calls.Add("ricerca");
            return Task.FromResult("estratto utile");
        }

        Task<string> RunLocal(CancellationToken _)
        {
            calls.Add("locale");
            return Task.FromResult("riepilogo locale");
        }

        var reply = await runner.RunAsync(
            "incarico fittizio", Gemini, HuggingFace, Retrieve, new InlineProgress(steps.Add),
            runLocalProcedure: useLocalProcedure ? RunLocal : null);

        Assert.Equal("risultato finale", reply);
        var expectedCalls = useLocalProcedure
            ? new[] { "locale", "bozza", "ricerca", "verifica", "risultato" }
            : new[] { "bozza", "ricerca", "verifica", "risultato" };
        Assert.Equal(expectedCalls, calls);
        Assert.Equal(Enumerable.Range(1, expectedCalls.Length), steps.Select(step => step.Step));
        Assert.All(steps, step => Assert.Equal(expectedCalls.Length, step.Total));
    }

    [Fact]
    public async Task KeepsBothGeminiPromptsWithinTheBrowserLimit()
    {
        var runner = new AutonomousWorkflowRunner();
        var calls = 0;
        var task = new string('a', AutonomousWorkflowRunner.MaximumTaskLength);
        Task<string> Gemini(string message, CancellationToken _)
        {
            Assert.InRange(message.Length, 1, 4_000);
            if (calls == 0)
            {
                Assert.Contains(task, message);
                Assert.Contains("esito di prova", message);
                Assert.EndsWith("[estratto]", message);
            }
            calls++;
            return Task.FromResult(new string('x', 12_000));
        }

        Task<string> HuggingFace(string message, CancellationToken _)
        {
            Assert.InRange(message.Length, 1, 20_000);
            Assert.Contains("esito di prova", message);
            return Task.FromResult(new string('y', 9_000));
        }

        var result = await runner.RunAsync(
            task, Gemini, HuggingFace, runLocalProcedure: _ => Task.FromResult("esito di prova " + new string('z', 5_000)));

        Assert.NotEmpty(result);
        Assert.Equal(2, calls);
    }

    [Fact]
    public async Task StopsBeforeProviderCallsWhenLocalProcedureFails()
    {
        var providerCalls = 0;
        Task<string> Provider(string _, CancellationToken __)
        {
            providerCalls++;
            return Task.FromResult("risposta");
        }

        var error = await Assert.ThrowsAsync<InvalidOperationException>(() => new AutonomousWorkflowRunner().RunAsync(
            "incarico", Provider, Provider, runLocalProcedure: _ => throw new IOException("errore fittizio")));

        Assert.Contains("procedura locale", error.Message);
        Assert.IsType<IOException>(error.InnerException);
        Assert.Equal(0, providerCalls);
    }

    [Fact]
    public async Task StopsBeforeProviderCallsWhenLocalProcedureIsCancelled()
    {
        using var source = new CancellationTokenSource();
        var providerCalls = 0;
        Task<string> Provider(string _, CancellationToken __)
        {
            providerCalls++;
            return Task.FromResult("risposta");
        }
        Task<string> RunLocal(CancellationToken token)
        {
            Assert.Equal(source.Token, token);
            source.Cancel();
            return Task.FromResult("riepilogo locale");
        }

        await Assert.ThrowsAnyAsync<OperationCanceledException>(() => new AutonomousWorkflowRunner().RunAsync(
            "incarico", Provider, Provider, cancellationToken: source.Token, runLocalProcedure: RunLocal));
        Assert.Equal(0, providerCalls);
    }

    [Fact]
    public async Task StopsWhenTheReviewFailsAndIdentifiesTheFailedStage()
    {
        var geminiCalls = 0;
        Task<string> Gemini(string _, CancellationToken __)
        {
            geminiCalls++;
            return Task.FromResult("bozza");
        }

        var failure = await Assert.ThrowsAsync<InvalidOperationException>(() => new AutonomousWorkflowRunner().RunAsync(
            "incarico", Gemini, (_, _) => throw new HttpRequestException("HTTP 503")));

        Assert.Contains("Hugging Face", failure.Message);
        Assert.Contains("503", failure.Message);
        Assert.Equal(1, geminiCalls);
    }

    [Fact]
    public async Task DoesNotStartAnotherProviderAfterCancellation()
    {
        using var source = new CancellationTokenSource();
        var calls = 0;
        Task<string> FirstStage(string _, CancellationToken __)
        {
            calls++;
            source.Cancel();
            return Task.FromResult("bozza");
        }

        await Assert.ThrowsAnyAsync<OperationCanceledException>(() => new AutonomousWorkflowRunner().RunAsync(
            "incarico", FirstStage, (_, _) => throw new InvalidOperationException(), cancellationToken: source.Token));

        Assert.Equal(1, calls);
    }

    private sealed class InlineProgress(Action<AutonomousWorkflowProgress> report) : IProgress<AutonomousWorkflowProgress>
    {
        public void Report(AutonomousWorkflowProgress value) => report(value);
    }
}

