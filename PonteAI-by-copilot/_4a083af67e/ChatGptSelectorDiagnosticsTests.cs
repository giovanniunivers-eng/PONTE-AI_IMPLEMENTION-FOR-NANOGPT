using Microsoft.Data.Sqlite;
using Microsoft.Playwright;
using PonteAI.Browser;
using PonteAI.Core.Commands;
using Xunit;

namespace PonteAI.Tests;

public sealed class ChatGptSelectorDiagnosticsTests
{
    [Fact]
    public async Task CurrentChatGptLayoutRequiresAssistantInLatestCompletedTurn()
    {
        using var playwright = await Playwright.CreateAsync();
        var executable = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
            "Google", "Chrome", "Application", "chrome.exe");
        await using var chromium = await playwright.Chromium.LaunchAsync(new()
        {
            ExecutablePath = executable,
            Headless = true
        });
        var page = await chromium.NewPageAsync(new() { ServiceWorkers = ServiceWorkerPolicy.Block });
        await page.RouteAsync("**/*", async route =>
        {
            if (route.Request.Url == "https://chatgpt.com/c/one")
            {
                await route.FulfillAsync(new()
                {
                    Status = 200,
                    ContentType = "text/html",
                    Body = """
                        <main>
                          <div data-message-author-role="assistant">PONTEAI: DATA_ORA</div>
                          <div data-virtualized-turn>
                            <div data-turn-key="first">
                              <div data-talvt-turn-state="complete">
                                <div data-content-search-unit-key><h4 data-conversation-role="assistant"></h4><div data-response-body>PONTEAI: DATA_ORA</div></div>
                              </div>
                            </div>
                          </div>
                          <div data-virtualized-turn>
                            <div data-turn-key="second">
                              <div data-talvt-turn-state="complete">
                                <div data-content-search-unit-key><h4 data-conversation-role="user"></h4><div data-response-body>PONTEAI: CARTELLA_CORRENTE</div></div>
                                <div data-content-search-unit-key><h4 data-conversation-role="assistant"></h4><div data-response-body><pre><code>PONTEAI: VERSIONE_POWERSHELL</code></pre></div></div>
                              </div>
                            </div>
                          </div>
                          <div data-composer-markdown contenteditable="true" onkeydown="if(event.key==='Enter'){window.sent=this.innerText;event.preventDefault()}"></div>
                        </main>
                        """
                });
            }
            else
            {
                await route.AbortAsync();
            }
        });
        await page.GotoAsync("https://chatgpt.com/c/one");
        var site = new BrowserSite(
            "ChatGPT", "https://chatgpt.com/", "#prompt-textarea, [data-composer-markdown][contenteditable='true']",
            "[data-testid='send-button']", "[data-message-author-role='assistant']", "main h1",
            "[data-testid='stop-button']", "^/c/[A-Za-z0-9-]+/?$");
        var tab = new BrowserChatService.PlaywrightBrowserTab(Guid.NewGuid(), site, page);

        var snapshot = await tab.CaptureAsync(waitForComplete: true);
        Assert.True(snapshot.IsComplete);
        Assert.Contains("PONTEAI: VERSIONE_POWERSHELL", snapshot.LatestAssistantMessage);
        Assert.DoesNotContain("CARTELLA_CORRENTE", snapshot.LatestAssistantMessage);
        await tab.SendTextAsync("Risposta di prova", "https://chatgpt.com/c/one", "https://chatgpt.com/c/one");
        Assert.Equal("Risposta di prova", await page.EvaluateAsync<string>("() => window.sent"));

        await page.EvaluateAsync("""
            () => {
                delete window.sent;
                document.querySelectorAll('[data-conversation-role=assistant]')[1].parentElement.querySelector('[data-response-body]').textContent = 'Messaggio precedente';
            }
            """);
        await using var service = new BrowserChatService(testTabProvider: new SingleTabProvider(tab));
        var selection = Assert.Single(await service.RefreshPagesAsync());
        await page.EvaluateAsync("""
            () => {
                document.querySelectorAll('[data-conversation-role=assistant]')[1].parentElement.querySelector('[data-response-body]').innerHTML = '<pre><code>PONTEAI: VERSIONE_POWERSHELL</code></pre>';
            }
            """);
        var proposal = await service.ReadProposalAsync(selection.Id);
        Assert.Equal(PredefinedOperation.PowerShellVersion, proposal.Context.Operation);
        var databasePath = Path.Combine(Path.GetTempPath(), $"point-audit-{Guid.NewGuid():N}.db");
        try
        {
            var audit = new SqliteAuditStore(databasePath);
            var coordinator = new CommandCoordinator(new DefaultCommandPolicy(), new PowerShellExecutor(), audit);
            await coordinator.InitializeAsync();
            var pending = await coordinator.SubmitPredefinedAsync("Browser ChatGPT offline", proposal.Context.Operation);
            service.BeginDecision(proposal.Context);
            var result = await coordinator.ApproveAsync(
                pending.Id, beforeExecutionValidation: ct => service.ValidateProposalAsync(proposal.Context, ct));
            Assert.Equal(CommandState.Completed, result.State);
            Assert.Equal(0, result.ExitCode);
            Assert.False(string.IsNullOrWhiteSpace(result.Output));
            Assert.Equal("undefined", await page.EvaluateAsync<string>("() => typeof window.sent"));
            service.CompleteDecision(proposal.Context, approved: true);
            await service.SendConfirmedReplyAsync(proposal.Context, "Operazione completata.");
            Assert.Equal("Operazione completata.", await page.EvaluateAsync<string>("() => window.sent"));
            var entry = Assert.Single(await audit.GetRecentAsync(10, CancellationToken.None));
            Assert.Equal(nameof(CommandState.Completed), entry.Decision);
            Assert.Equal(PredefinedOperation.PowerShellVersion, entry.PredefinedOperation);
        }
        finally
        {
            using var connection = new SqliteConnection(new SqliteConnectionStringBuilder
            {
                DataSource = databasePath,
                Mode = SqliteOpenMode.ReadWriteCreate
            }.ToString());
            SqliteConnection.ClearPool(connection);
            File.Delete(databasePath);
        }

        await page.EvaluateAsync("() => document.querySelectorAll('[data-talvt-turn-state]')[1].setAttribute('data-talvt-turn-state', 'streaming')");
        Assert.False((await tab.CaptureAsync(waitForComplete: false)).IsComplete);

        await page.EvaluateAsync("""
            () => {
                const unit = document.querySelectorAll('[data-conversation-role=assistant]')[1].parentElement;
                const extra = document.createElement('div');
                extra.setAttribute('data-response-body', '');
                unit.appendChild(extra);
            }
            """);
        await Assert.ThrowsAsync<InvalidOperationException>(() => tab.CaptureAsync(waitForComplete: true));

        await page.EvaluateAsync("() => document.querySelectorAll('[data-virtualized-turn]')[1].querySelector('[data-conversation-role=assistant]').parentElement.remove()");
        var missing = await tab.CaptureAsync(waitForComplete: false);
        Assert.False(missing.IsComplete);
        Assert.Empty(missing.LatestAssistantMessage);
        await Assert.ThrowsAsync<InvalidOperationException>(() => tab.CaptureAsync(waitForComplete: true));
    }

    [Fact]
    public async Task ActualDomCaptureReadsOnlyNewAssistantAndBlocksChangedConversation()
    {
        using var playwright = await Playwright.CreateAsync();
        var executable = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
            "Google", "Chrome", "Application", "chrome.exe");
        await using var chromium = await playwright.Chromium.LaunchAsync(new()
        {
            ExecutablePath = executable,
            Headless = true
        });
        var page = await chromium.NewPageAsync(new() { ServiceWorkers = ServiceWorkerPolicy.Block });
        await page.RouteAsync("**/*", async route =>
        {
            if (route.Request.Url.StartsWith("https://chatgpt.com/c/", StringComparison.Ordinal))
            {
                await route.FulfillAsync(new()
                {
                    Status = 200,
                    ContentType = "text/html",
                    Body = """
                        <main>
                          <div data-message-author-role="assistant">Risposta precedente</div>
                          <div data-message-author-role="user">PONTEAI: DATA_ORA</div>
                          <textarea id="prompt-textarea"></textarea>
                          <button data-testid="send-button" onclick="window.sent = document.querySelector('#prompt-textarea').value">Invia</button>
                        </main>
                        """
                });
            }
            else
            {
                await route.AbortAsync();
            }
        });
        await page.GotoAsync("https://chatgpt.com/c/one");
        var site = new BrowserSite(
            "ChatGPT", "https://chatgpt.com/", "#prompt-textarea",
            "[data-testid='send-button']", "[data-message-author-role='assistant']", "main h1",
            "[data-testid='stop-button']", "^/c/[A-Za-z0-9-]+/?$");
        var tab = new BrowserChatService.PlaywrightBrowserTab(Guid.NewGuid(), site, page);
        await using var service = new BrowserChatService(testTabProvider: new SingleTabProvider(tab));
        var selection = Assert.Single(await service.RefreshPagesAsync());

        await page.EvaluateAsync("""
            () => {
                const message = document.createElement('div');
                message.setAttribute('data-message-author-role', 'assistant');
                message.innerHTML = '<pre><code>PONTEAI: VERSIONE_POWERSHELL</code></pre>';
                document.querySelector('main').appendChild(message);
            }
            """);
        var proposal = await service.ReadProposalAsync(selection.Id);
        Assert.Equal(PonteAI.Core.Commands.PredefinedOperation.PowerShellVersion, proposal.Context.Operation);
        await Assert.ThrowsAsync<InvalidOperationException>(() => service.ReadProposalAsync(selection.Id));
        service.BeginDecision(proposal.Context);
        service.CompleteDecision(proposal.Context, approved: false);
        await service.SendConfirmedReplyAsync(proposal.Context, "Operazione rifiutata.");
        Assert.Equal("Operazione rifiutata.", await page.EvaluateAsync<string>("() => window.sent"));

        await page.GotoAsync("https://chatgpt.com/c/two");
        await Assert.ThrowsAsync<InvalidOperationException>(() => service.ValidateProposalAsync(proposal.Context));
    }

    [Fact]
    public async Task DiagnosticReportsOnlyStructureAndRejectsChangedConversation()
    {
        using var playwright = await Playwright.CreateAsync();
        var executable = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
            "Google", "Chrome", "Application", "chrome.exe");
        await using var browser = await playwright.Chromium.LaunchAsync(new()
        {
            ExecutablePath = executable,
            Headless = true
        });
        var page = await browser.NewPageAsync(new() { ServiceWorkers = ServiceWorkerPolicy.Block });
        await page.RouteAsync("**/*", async route =>
        {
            if (route.Request.Url.StartsWith("https://chatgpt.com/c/", StringComparison.Ordinal))
            {
                await route.FulfillAsync(new()
                {
                    Status = 200,
                    ContentType = "text/html",
                    Body = """
                        <main>
                          <article data-testid="conversation-turn-1">
                            <div data-message-author-role="user">SEGRETO UTENTE</div>
                          </article>
                          <article data-testid="conversation-turn-2">
                            <div data-message-author-role="assistant" data-message-id="SEGRETO ID">SEGRETO ASSISTENTE</div>
                            <button data-testid="copy-turn-action-button">Copia</button>
                          </article>
                          <button data-testid="stop-button">Stop</button>
                        </main>
                        """
                });
            }
            else
            {
                await route.AbortAsync();
            }
        });
        const string selected = "https://chatgpt.com/c/one";
        await page.GotoAsync(selected);

        var result = await ChatGptSelectorDiagnostics.CaptureAsync(page, selected, selected);

        Assert.Contains("\"count\": 1", result);
        Assert.Contains("conversation-turn-2", result);
        Assert.Contains("\"hasMessageId\": true", result);
        Assert.DoesNotContain("SEGRETO", result);

        await page.GotoAsync("https://chatgpt.com/c/two");
        await Assert.ThrowsAsync<InvalidOperationException>(
            () => ChatGptSelectorDiagnostics.CaptureAsync(page, selected, selected));
        await Assert.ThrowsAsync<InvalidOperationException>(
            () => ChatGptSelectorDiagnostics.CaptureAsync(page, "http://chatgpt.com/c/two", "http://chatgpt.com/c/two"));
    }

    private sealed class SingleTabProvider(IBrowserChatTab tab) : IBrowserChatTabProvider
    {
        public Task<IReadOnlyList<IBrowserChatTab>> GetTabsAsync() =>
            Task.FromResult<IReadOnlyList<IBrowserChatTab>>([tab]);
    }
}
