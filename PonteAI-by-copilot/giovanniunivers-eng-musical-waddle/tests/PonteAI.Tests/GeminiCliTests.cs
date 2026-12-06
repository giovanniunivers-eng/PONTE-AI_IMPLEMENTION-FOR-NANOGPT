using Microsoft.Playwright;
using PonteAI.Api;
using PonteAI.Browser;
using PonteAI.Cli;
using Xunit;

namespace PonteAI.Tests;

public sealed class GeminiCliTests
{
    private const string Url = "https://gemini.google.com/app/point-test";

    [Theory]
    [InlineData("testo", 0, "MARCATORE-POINT", 1)]
    [InlineData("risposta-identica", 0, "MARCATORE-POINT", 1)]
    [InlineData("streaming", 0, "MARCATORE-POINT", 1)]
    [InlineData("esistente-compositore-in-ritardo", 0, "MARCATORE-POINT", 1)]
    [InlineData("esistente-storico-in-ritardo", 0, "MARCATORE-POINT", 1)]
    [InlineData("esistente-cambio-durante-attesa", 1, "conversazione cambiata", 0)]
    [InlineData("pulsante-nascosto", 0, "MARCATORE-POINT", 1)]
    [InlineData("bozza", 1, "bozza", 0)]
    [InlineData("due-compositori", 1, "ambiguo", 0)]
    [InlineData("due-pulsanti", 1, "ambiguo", 0)]
    [InlineData("chat-occupata", 1, "generazione", 0)]
    [InlineData("turno-estraneo", 1, "non corrisponde", 1)]
    [InlineData("cambio-conversazione", 1, "conversazione cambiata", 1)]
    [InlineData("nuova-chat", 0, "MARCATORE-POINT", 1)]
    [InlineData("nuova-chat-parametro", 0, "MARCATORE-POINT", 1)]
    [InlineData("nuova-chat-non-vuota", 1, "nessun invio", 0)]
    [InlineData("nuova-chat-compositore-in-ritardo", 0, "MARCATORE-POINT", 1)]
    [InlineData("nuova-chat-compositori-in-ritardo", 1, "ambiguo", 0)]
    [InlineData("nuova-chat-cambio-durante-attesa", 1, "conversazione cambiata", 0)]
    [InlineData("nuova-chat-primo-turno-in-ritardo", 0, "MARCATORE-POINT", 1)]
    [InlineData("nuova-chat-secondo-cambio", 1, "conversazione cambiata", 1)]
    [InlineData("layout-moderno", 0, "MARCATORE-POINT", 1)]
    [InlineData("layout-moderno-streaming", 0, "MARCATORE-POINT", 1)]
    [InlineData("layout-moderno-turno-duplicato", 1, "altro turno", 1)]
    public async Task BrowserExchangeOnlyReturnsConfirmedReply(
        string scenario, int exitCode, string expected, int sends)
    {
        using var playwright = await Playwright.CreateAsync();
        await using var browser = await playwright.Chromium.LaunchAsync(new()
        {
            ExecutablePath = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
                "Google", "Chrome", "Application", "chrome.exe"),
            Headless = true
        });
        var newChat = scenario.StartsWith("nuova-chat", StringComparison.Ordinal);
        var url = newChat
            ? BrowserChatService.GeminiHome + (scenario == "nuova-chat-parametro" ? "?pli=1" : "")
            : Url;
        var page = await browser.NewPageAsync(new() { ServiceWorkers = ServiceWorkerPolicy.Block });
        await page.RouteAsync("**/*", route => route.Request.Url == url
            ? route.FulfillAsync(new() { ContentType = "text/html", Body = Fixture })
            : route.AbortAsync());
        await page.GotoAsync(url);
        await page.EvaluateAsync("scenario => window.setup(scenario)", scenario);

        var site = new BrowserSite("Gemini", "https://gemini.google.com/app", ".ql-editor", ".send-button",
            "message-content", "main h1", ConversationUrlPattern: "^/app/[A-Za-z0-9_-]+/?$");
        var tab = new BrowserChatService.PlaywrightBrowserTab(Guid.NewGuid(), site, page);
        using var output = new StringWriter();
        using var error = new StringWriter();
        var args = newChat
            ? new[] { "chat", "--provider", "gemini", "--nuova", "--incarico", "Prova POINT-123" }
            : new[] { "chat", "--provider", "gemini", "--conversazione", Url, "--incarico", "Prova POINT-123" };
        var result = await ProjectCli.RunAsync(
            args,
            new ProjectTaskRunner(), output, error,
            browserFactory: () => new BrowserChatService(testTabProvider: new SingleTab(tab)));

        Assert.True(exitCode == result, error.ToString());
        if (result == 0)
        {
            Assert.Equal(expected, output.ToString().Trim());
        }
        else
        {
            Assert.Empty(output.ToString());
            Assert.Contains(expected, error.ToString(), StringComparison.OrdinalIgnoreCase);
        }

        Assert.Equal(sends, await page.EvaluateAsync<int>("() => window.sends"));
        if (scenario == "bozza")
        {
            Assert.Equal("Bozza da conservare", await page.Locator(".ql-editor").InnerTextAsync());
        }
    }

    private sealed class SingleTab(IBrowserChatTab tab) : IBrowserChatTabProvider
    {
        public Task<IReadOnlyList<IBrowserChatTab>> GetTabsAsync() =>
            Task.FromResult<IReadOnlyList<IBrowserChatTab>>([tab]);
    }

    private const string Fixture = """
        <main>
          <div class="conversation-container" id="turno-vecchio">
            <user-query><span class="query-text">Vecchia domanda</span></user-query>
            <model-response><message-content>Vecchia risposta</message-content><button data-test-id="copy-button">Copia</button></model-response>
          </div>
          <form onsubmit="return false">
            <rich-textarea><div class="ql-editor" role="textbox" contenteditable="true"></div></rich-textarea>
            <button type="button" class="send-button" onclick="window.send()">Invia</button>
          </form>
        </main>
        <script>
        window.sends = 0;
        const editor = () => document.querySelector('.ql-editor');
        const modernTurn = (id, prompt, answer, settled) => {
            const turn = document.createElement('div');
            turn.id = id;
            turn.dataset.testid = 'latest-turn-exchange';
            turn.innerHTML = '<section data-test-id="user-query"><div data-testid="user-prompt-content"></div></section>' +
                '<section data-test-id="model-response"><div data-model-response-turn-id></div>' +
                '<div data-testid="chat-response-action-bar"><button>Testo estraneo</button></div></section>';
            turn.querySelector('[data-testid="user-prompt-content"]').textContent = prompt;
            turn.querySelector('[data-model-response-turn-id]').textContent = answer;
            turn.querySelector('[data-test-id="model-response"]').dataset.turnStatus = settled ? 'settled' : 'streaming';
            return turn;
        };
        window.setup = scenario => {
            window.scenario = scenario;
            if (scenario.startsWith('layout-moderno')) {
                document.querySelector('#turno-vecchio').replaceWith(modernTurn('turno-vecchio', 'Vecchia domanda', 'Vecchia risposta', true));
            }
            if (scenario.startsWith('nuova-chat') && scenario !== 'nuova-chat-non-vuota') {
                document.querySelector('#turno-vecchio').remove();
            }
            if (scenario === 'esistente-storico-in-ritardo') {
                const previous = document.querySelector('#turno-vecchio');
                previous.remove();
                setTimeout(() => document.querySelector('form').before(previous), 1500);
            }
            if (scenario === 'esistente-compositore-in-ritardo' || scenario === 'esistente-cambio-durante-attesa' ||
                scenario === 'nuova-chat-compositore-in-ritardo' ||
                scenario === 'nuova-chat-compositori-in-ritardo' ||
                scenario === 'nuova-chat-cambio-durante-attesa') {
                const form = document.querySelector('form');
                form.hidden = true;
                setTimeout(() => {
                    if (scenario.endsWith('cambio-durante-attesa')) {
                        history.pushState({}, '', '/app/other');
                        return;
                    }
                    if (scenario === 'nuova-chat-compositori-in-ritardo') {
                        const field = form.querySelector('rich-textarea');
                        field.after(field.cloneNode(true));
                    }
                    form.hidden = false;
                }, 1500);
            }
            if (scenario === 'risposta-identica') document.querySelector('message-content').textContent = 'MARCATORE-POINT';
            if (scenario === 'bozza') editor().textContent = 'Bozza da conservare';
            if (scenario === 'due-compositori') document.querySelector('rich-textarea').after(document.querySelector('rich-textarea').cloneNode(true));
            if (scenario === 'due-pulsanti' || scenario === 'pulsante-nascosto') {
                const extra = document.querySelector('.send-button').cloneNode(true);
                extra.hidden = scenario === 'pulsante-nascosto';
                document.querySelector('form').append(extra);
            }
            if (scenario === 'chat-occupata') {
                const stop = document.createElement('button');
                stop.className = 'stop-button';
                stop.textContent = 'Interrompi';
                document.querySelector('form').append(stop);
            }
        };
        window.send = () => {
            window.sends++;
            if (window.scenario === 'nuova-chat-primo-turno-in-ritardo') {
                setTimeout(addTurn, 18_000);
            } else {
                addTurn();
            }
        };
        const addTurn = () => {
            if (window.scenario.startsWith('layout-moderno')) {
                const streaming = window.scenario !== 'layout-moderno';
                const turn = modernTurn('nuovo-turno', editor().innerText, streaming ? 'Parziale' : 'MARCATORE-POINT', !streaming);
                document.querySelector('form').before(turn);
                editor().textContent = '';
                if (streaming) setTimeout(() => {
                    if (window.scenario === 'layout-moderno-turno-duplicato') {
                        document.querySelector('form').before(modernTurn('turno-estraneo', turn.querySelector('[data-testid="user-prompt-content"]').textContent, 'Altra risposta', true));
                        return;
                    }
                    turn.id = 'turno-id-definitivo';
                    turn.querySelector('[data-model-response-turn-id]').textContent = 'MARCATORE-POINT';
                    turn.querySelector('[data-test-id="model-response"]').dataset.turnStatus = 'settled';
                }, 1400);
                return;
            }
            if (window.scenario === 'cambio-conversazione') {
                history.pushState({}, '', '/app/other');
                return;
            }
            const turn = document.createElement('div');
            turn.className = 'conversation-container';
            turn.id = 'nuovo-turno';
            const incremental = window.scenario === 'streaming';
            turn.innerHTML = '<user-query><span class="query-text"></span></user-query>' +
                '<model-response><message-content></message-content><button data-test-id="copy-button">Copia</button></model-response>';
            turn.querySelector('.query-text').textContent = window.scenario === 'turno-estraneo' ? 'Altro testo' : editor().innerText;
            const body = turn.querySelector('message-content');
            body.textContent = incremental ? 'Testo parziale' : 'MARCATORE-POINT';
            if (incremental) {
                body.setAttribute('aria-busy', 'true');
                setTimeout(() => {
                    body.textContent = 'MARCATORE-POINT';
                    body.removeAttribute('aria-busy');
                }, 1400);
            }
            document.querySelector('form').before(turn);
            editor().textContent = '';
            if (window.scenario.startsWith('nuova-chat')) {
                history.pushState({}, '', '/app/new-chat');
                if (window.scenario === 'nuova-chat-secondo-cambio') {
                    setTimeout(() => history.pushState({}, '', '/app/other'), 450);
                }
            }
        };
        </script>
        """;
}
