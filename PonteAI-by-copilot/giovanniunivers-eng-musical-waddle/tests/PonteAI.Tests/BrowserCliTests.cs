using Microsoft.Playwright;
using PonteAI.Api;
using PonteAI.Browser;
using PonteAI.Cli;
using Xunit;

namespace PonteAI.Tests;

public sealed class BrowserCliTests
{
    [Fact]
    public async Task ChatCommandUsesSelectedOfflineBrowserConversation()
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
            if (route.Request.Url == "https://chatgpt.com/c/point-test")
            {
                await route.FulfillAsync(new()
                {
                    Status = 200,
                    ContentType = "text/html",
                    Body = """
                        <main>
                          <div data-message-author-role="assistant">Risposta precedente</div>
                          <textarea id="prompt-textarea"></textarea>
                          <button data-testid="send-button" onclick="
                            window.sent = document.querySelector('#prompt-textarea').value;
                            const user = document.createElement('div');
                            user.setAttribute('data-message-author-role', 'user');
                            user.textContent = window.sent;
                            document.querySelector('main').appendChild(user);
                            const reply = document.createElement('div');
                            reply.setAttribute('data-message-author-role', 'assistant');
                            reply.textContent = 'RISPOSTA_POINT_TEST';
                            document.querySelector('main').appendChild(reply);">Invia</button>
                        </main>
                        """
                });
            }
            else
            {
                await route.AbortAsync();
            }
        });
        await page.GotoAsync("https://chatgpt.com/c/point-test");
        var site = new BrowserSite(
            "ChatGPT", "https://chatgpt.com/", "#prompt-textarea", "[data-testid='send-button']",
            "[data-message-author-role='assistant']", "main h1", "[data-testid='stop-button']",
            "^/c/[A-Za-z0-9-]+/?$");
        var tab = new BrowserChatService.PlaywrightBrowserTab(Guid.NewGuid(), site, page);
        using var output = new StringWriter();
        using var error = new StringWriter();
        var result = await ProjectCli.RunAsync(
            ["chat", "--conversazione", "https://chatgpt.com/c/point-test",
                "--incarico", "Ripeti RISPOSTA_POINT_TEST"],
            new ProjectTaskRunner(), output, error,
            browserFactory: () => new BrowserChatService(testTabProvider: new TabProvider(tab)));

        Assert.True(result == 0, error.ToString());
        Assert.Equal("RISPOSTA_POINT_TEST", output.ToString().Trim());
        Assert.Equal("Ripeti RISPOSTA_POINT_TEST", await page.EvaluateAsync<string>("() => window.sent"));
    }

    [Fact]
    public async Task DuplicateConversationIsRejectedWithoutReadingOrSending()
    {
        var first = new FakeTab();
        var second = new FakeTab();
        await using var service = new BrowserChatService(testTabProvider: new TabProvider(first, second));
        await Assert.ThrowsAsync<InvalidOperationException>(
            () => service.SelectChatGptAsync("https://chatgpt.com/c/point-test"));
        Assert.Equal(0, first.Captures + second.Captures);
        Assert.Equal(0, first.Sends + second.Sends);
    }

    [Fact]
    public async Task ChangedConversationIsRejectedBeforeSending()
    {
        var tab = new ChangingTab();
        await using var service = new BrowserChatService(testTabProvider: new TabProvider(tab));
        var selection = await service.SelectChatGptAsync("https://chatgpt.com/c/point-test");
        tab.Url = "https://chatgpt.com/c/another";
        await Assert.ThrowsAsync<InvalidOperationException>(() => service.SendAsync(selection.Id, "Prova"));
        Assert.False(tab.Sent);
    }

    private sealed class TabProvider(params IBrowserChatTab[] tabs) : IBrowserChatTabProvider
    {
        public Task<IReadOnlyList<IBrowserChatTab>> GetTabsAsync() =>
            Task.FromResult<IReadOnlyList<IBrowserChatTab>>(tabs);
    }

    private sealed class FakeTab : IBrowserChatTab
    {
        public Guid Id { get; } = Guid.NewGuid();
        public string SiteName => "ChatGPT";
        public string CurrentUrl => "https://chatgpt.com/c/point-test";
        public int Captures { get; private set; }
        public int Sends { get; private set; }
        public Task<BrowserChatSnapshot> CaptureAsync(bool waitForComplete, CancellationToken cancellationToken = default)
        {
            Captures++;
            throw new InvalidOperationException("La scheda non deve essere letta.");
        }
        public Task SendTextAsync(string text, string expectedUrl, string expectedConversation,
            CancellationToken cancellationToken = default)
        {
            Sends++;
            throw new InvalidOperationException("La scheda non deve ricevere messaggi.");
        }

    }

    private sealed class ChangingTab : IBrowserChatTab
    {
        public Guid Id { get; } = Guid.NewGuid();
        public string SiteName => "ChatGPT";
        public string Url { get; set; } = "https://chatgpt.com/c/point-test";
        public string CurrentUrl => Url;
        public bool Sent { get; private set; }
        public Task<BrowserChatSnapshot> CaptureAsync(bool waitForComplete, CancellationToken cancellationToken = default) =>
            Task.FromResult(new BrowserChatSnapshot(Url, "Chat", Url, "Risposta precedente", true));
        public Task SendTextAsync(string text, string expectedUrl, string expectedConversation,
            CancellationToken cancellationToken = default)
        {
            Sent = true;
            return Task.CompletedTask;
        }
    }
}
