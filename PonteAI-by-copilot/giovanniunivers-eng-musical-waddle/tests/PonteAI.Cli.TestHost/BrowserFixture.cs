using System.Text;
using Microsoft.Playwright;
using PonteAI.Api;
using PonteAI.Browser;
using PonteAI.Cli;

internal static class BrowserFixture
{
    public static async Task<int> RunAsync(string[] args)
    {
        Console.InputEncoding = Encoding.UTF8;
        Console.OutputEncoding = Encoding.UTF8;
        var gemini = args.Contains("gemini", StringComparer.Ordinal);
        var url = gemini ? "https://gemini.google.com/app/point-test" : "https://chatgpt.com/c/point-test";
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
            if (route.Request.Url == url)
            {
                await route.FulfillAsync(new()
                {
                    Status = 200,
                    ContentType = "text/html; charset=utf-8",
                    Body = gemini
                        ? """
                          <main>
                            <user-query id="old"><span class="query-text">Domanda vecchia</span></user-query>
                            <model-response><message-content>Risposta vecchia</message-content><button data-test-id="copy-button">Copia</button></model-response>
                            <rich-textarea><div class="ql-editor" role="textbox" contenteditable="true"></div></rich-textarea>
                            <button class="send-button" onclick="
                              const editor = document.querySelector('.ql-editor');
                              const text = editor.innerText.trim();
                              const turn = document.createElement('div');
                              turn.innerHTML = '<user-query id=&quot;new&quot;><span class=&quot;query-text&quot;></span></user-query><model-response><message-content></message-content><button data-test-id=&quot;copy-button&quot;>Copia</button></model-response>';
                              turn.querySelector('.query-text').textContent = text;
                              turn.querySelector('message-content').textContent = text === 'Ripeti &quot;È POINT&quot; &amp; basta' ? 'È POINT' : 'INCARICO_NON_ATTESO';
                              document.querySelector('rich-textarea').before(turn);
                              editor.textContent = '';">Invia</button>
                          </main>
                          """
                        : """
                        <main>
                          <div data-message-author-role="assistant">Risposta precedente</div>
                          <textarea id="prompt-textarea"></textarea>
                          <button data-testid="send-button" onclick="
                            const text = document.querySelector('#prompt-textarea').value;
                            const user = document.createElement('div');
                            user.setAttribute('data-message-author-role', 'user');
                            user.textContent = text;
                            document.querySelector('main').appendChild(user);
                            const reply = document.createElement('div');
                            reply.setAttribute('data-message-author-role', 'assistant');
                            reply.textContent = text === 'Ripeti RISPOSTA_POINT_TEST' ? 'RISPOSTA_POINT_TEST' : 'INCARICO_NON_ATTESO';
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
        await page.GotoAsync(url);
        var site = gemini
            ? new BrowserSite("Gemini", "https://gemini.google.com/app", ".ql-editor", ".send-button",
                "message-content", "main h1", ConversationUrlPattern: "^/app/[A-Za-z0-9_-]+/?$")
            : new BrowserSite(
            "ChatGPT", "https://chatgpt.com/", "#prompt-textarea", "[data-testid='send-button']",
            "[data-message-author-role='assistant']", "main h1", "[data-testid='stop-button']",
            "^/c/[A-Za-z0-9-]+/?$");
        var tab = new BrowserChatService.PlaywrightBrowserTab(Guid.NewGuid(), site, page);
        return await ProjectCli.RunAsync(
            args, new ProjectTaskRunner(), Console.Out, Console.Error,
            browserFactory: () => new BrowserChatService(testTabProvider: new SingleTabProvider(tab)));
    }

    private sealed class SingleTabProvider(IBrowserChatTab tab) : IBrowserChatTabProvider
    {
        public Task<IReadOnlyList<IBrowserChatTab>> GetTabsAsync() =>
            Task.FromResult<IReadOnlyList<IBrowserChatTab>>([tab]);
    }
}
