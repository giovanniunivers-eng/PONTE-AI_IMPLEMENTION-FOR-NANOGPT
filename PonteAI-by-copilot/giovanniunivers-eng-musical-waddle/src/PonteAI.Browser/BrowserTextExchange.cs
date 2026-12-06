using System.Diagnostics;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.Playwright;

namespace PonteAI.Browser;

internal static class BrowserTextExchange
{
    private const string ChatGptComposer = "#prompt-textarea, [data-composer-markdown][contenteditable='true']";
    private const string ChatGptSend = "button[data-testid='send-button'], button[data-composer-send-button]";
    private const string GeminiComposer = "[data-test-id='prompt-input'][contenteditable='true'], rich-textarea .ql-editor[contenteditable='true'], div[role='textbox'][contenteditable='true']";
    private const string GeminiSend = "button.send-button, button[data-test-id='send-button'], button[aria-label='Send message' i], button[aria-label='Invia messaggio' i]";
    private static readonly TimeSpan GeminiLoadingTimeout = TimeSpan.FromSeconds(15);

    public static async Task<BrowserReply> RunAsync(
        IPage page, string url, string prompt, bool gemini, bool newGemini, CancellationToken cancellationToken)
    {
        var origin = gemini ? "https://gemini.google.com" : "https://chatgpt.com";
        var composerSelector = gemini ? GeminiComposer : ChatGptComposer;
        var sendSelector = gemini ? GeminiSend : ChatGptSend;
        var site = gemini ? "Gemini" : "ChatGPT";
        Task<Turn> ReadAsync(string? baseline, bool allowNewPath = false) =>
            ReadTurnAsync(page, url, origin, prompt, baseline, composerSelector, gemini, newGemini, allowNewPath);

        cancellationToken.ThrowIfCancellationRequested();
        var composer = page.Locator(composerSelector).Filter(new() { Visible = true });
        var startup = Stopwatch.StartNew();
        var before = await ReadAsync(null);
        var composerCount = await composer.CountAsync();
        while (gemini && composerCount < 2 && (composerCount == 0 || before.Key is null)
            && startup.Elapsed < GeminiLoadingTimeout)
        {
            await Task.Delay(250, cancellationToken);
            before = await ReadAsync(null);
            composerCount = await composer.CountAsync();
        }

        if (composerCount != 1)
        {
            throw new InvalidOperationException($"Compositore {site} assente o ambiguo; nessun invio.");
        }

        if (before.Key is null || !before.Complete)
        {
            throw new InvalidOperationException("Nessun turno concluso riconosciuto o chat ancora in generazione; nessun invio.");
        }

        cancellationToken.ThrowIfCancellationRequested();
        await composer.EvaluateAsync(
            """
            (element, {url, origin}) => {
                if (location.href !== url || location.origin !== origin) {
                    throw new Error('Conversazione cambiata; nessun invio.');
                }
                const container = element.closest('form, input-container, .input-area-container');
                if ((element.value ?? element.innerText ?? '').trim() ||
                    container?.querySelector('[data-test-id="attachment-chip"], [data-testid="attachment-chip"], attachment-chip, file-preview, uploader-file-preview, [contenteditable="false"] img')) {
                    throw new Error('Il compositore contiene già una bozza o un allegato; nessun invio.');
                }
            }
            """, new { url, origin }, new() { Timeout = 5_000 });
        await composer.FillAsync(prompt, new() { Timeout = 5_000 });

        var button = page.Locator(sendSelector).Filter(new() { Visible = true });
        var buttonCount = await button.CountAsync();
        if (buttonCount > 1)
        {
            throw new InvalidOperationException("Controllo di invio ambiguo; il testo è rimasto nel compositore.");
        }
        bool click = buttonCount == 1;
        if (gemini && !click)
        {
            throw new InvalidOperationException("Pulsante di invio Gemini non riconosciuto; il testo è rimasto nel compositore.");
        }
        if (click)
        {
            await button.ClickAsync(new() { Trial = true, Timeout = 5_000 });
        }

        cancellationToken.ThrowIfCancellationRequested();
        var ready = await ReadAsync(null);
        if (!ready.Complete || ready.Key != before.Key || !ready.DraftMatches)
        {
            throw new InvalidOperationException("Il turno o il testo nel compositore è cambiato; nessun invio.");
        }

        // A submission with an uncertain outcome must never be retried here.
        if (click)
        {
            await button.ClickAsync(new() { Timeout = 5_000 });
        }
        else
        {
            await composer.PressAsync("Enter", new() { Timeout = 5_000 });
        }

        var elapsed = Stopwatch.StartNew();
        bool waitingForNewPath = newGemini;
        string? submittedKey = null;
        string? stableText = null;
        var stableCount = 0;
        while (elapsed.Elapsed < TimeSpan.FromSeconds(60))
        {
            cancellationToken.ThrowIfCancellationRequested();
            var turn = await ReadAsync(before.Key, waitingForNewPath);
            if (waitingForNewPath && turn.Url != url)
            {
                url = turn.Url;
                waitingForNewPath = false;
            }
            if (turn.Key is not null && turn.Key != before.Key)
            {
                if (turn.UserMatches)
                {
                    if (submittedKey is not null && turn.Key != submittedKey)
                    {
                        throw new InvalidOperationException("È comparso un altro turno dopo l'invio; risposta scartata.");
                    }
                    submittedKey = turn.Key;
                }
                else if (turn.Complete || submittedKey is not null)
                {
                    throw new InvalidOperationException("Il nuovo turno non corrisponde all'incarico inviato; risposta scartata.");
                }
            }

            if (!waitingForNewPath && turn.UserMatches && turn.Key == submittedKey && turn.Complete && !string.IsNullOrWhiteSpace(turn.Reply))
            {
                stableCount = string.Equals(turn.Reply, stableText, StringComparison.Ordinal) ? stableCount + 1 : 1;
                stableText = turn.Reply;
                if (stableCount == 3)
                {
                    return new BrowserReply(stableText) { ConversationUrl = turn.Url };
                }
            }
            else
            {
                stableCount = 0;
                stableText = null;
            }

            // Gemini may still be creating the first conversation before it can show the user turn.
            if (!newGemini && submittedKey is null && elapsed.Elapsed >= TimeSpan.FromSeconds(15))
            {
                break;
            }
            await Task.Delay(350, cancellationToken);
        }

        throw new TimeoutException(submittedKey is null
            ? $"Invio non confermato: {site} non ha mostrato il nuovo turno utente. Nessun reinvio automatico."
            : "Invio confermato dal nuovo turno utente, ma nessuna risposta completa e univoca entro 60 secondi.");
    }

    private static async Task<Turn> ReadTurnAsync(
        IPage page, string url, string origin, string prompt, string? baseline, string composerSelector,
        bool gemini, bool newGemini, bool allowNewPath)
    {
        var result = await page.EvaluateAsync<JsonElement>(
            """
            ({url, origin, prompt, baseline, composerSelector, gemini, newGemini, allowNewPath}) => {
                const newPath = allowNewPath && /^\/app\/[A-Za-z0-9_-]+\/?$/.test(location.pathname);
                if (location.origin !== origin || (location.href !== url && !newPath)) {
                    throw new Error('Origine o conversazione cambiata; operazione annullata.');
                }
                const normalize = text => (text ?? '').replace(/\s+/g, ' ').trim();
                const matches = text => normalize(text) === normalize(prompt);
                const visible = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
                const stop = [...document.querySelectorAll('button[data-testid="stop-button"],button[data-test-id="stop-button"],button.stop-button,button[aria-label="Stop generating" i],button[aria-label="Stop streaming" i],button[aria-label="Interrompi generazione" i],button[aria-label="Interrompi risposta" i]')].some(visible);
                const composers = [...document.querySelectorAll(composerSelector)].filter(visible);
                const draftMatches = composers.length === 1 && matches(composers[0].value ?? composers[0].innerText);
                const snapshot = (key, user, reply, complete) => {
                    const userMatches = baseline !== null && key !== baseline && !!user && matches(user.innerText);
                    return {url: location.href, key, userMatches, reply: userMatches && complete && reply ? reply.innerText : null, complete, draftMatches};
                };
                if (gemini) {
                    const legacy = 'user-query, model-response';
                    const modernUser = 'section[data-test-id="user-query"]';
                    const modernModel = 'section[data-test-id="model-response"]';
                    const modern = [...document.querySelectorAll(modernUser + ', ' + modernModel)];
                    const allTurns = [...document.querySelectorAll(legacy + ', ' + modernUser + ', ' + modernModel)];
                    if (newGemini && baseline === null) {
                        return snapshot('gemini:inizio', null, null, !stop && allTurns.length === 0);
                    }
                    if (modern.length) {
                        const turns = modern.filter(visible);
                        const i = turns.findLastIndex(el => el.matches(modernUser));
                        if (i < 0) return snapshot(null, null, null, false);
                        const user = turns[i];
                        const exchange = user.parentElement;
                        const candidate = turns.length - i === 2 ? turns[i + 1] : null;
                        const model = candidate?.parentElement === exchange ? candidate : null;
                        const bodies = model ? [...model.querySelectorAll('[data-model-response-turn-id]')].filter(visible) : [];
                        const texts = [...user.querySelectorAll('[data-testid="user-prompt-content"]')].filter(visible);
                        const reply = bodies.length === 1 ? bodies[0] : null;
                        // Gemini sostituisce l'ID provvisorio del turno durante la stessa risposta.
                        const key = 'gemini-moderno:' + modern.slice(0, modern.indexOf(user) + 1)
                            .filter(element => element.matches(modernUser)).length;
                        const complete = !stop && reply !== null && model.getAttribute('data-turn-status') === 'settled'
                            && !model.matches('[aria-busy="true"]') && !reply.matches('[aria-busy="true"]');
                        return snapshot(key, texts.length === 1 ? texts[0] : null, reply, complete);
                    }
                    const turns = allTurns.filter(visible);
                    const i = turns.findLastIndex(el => el.tagName === 'USER-QUERY');
                    if (i < 0) return snapshot(null, null, null, false);
                    const user = turns[i];
                    const userText = [...user.querySelectorAll('.query-text')].filter(visible);
                    const model = turns.length - i === 2 ? turns[i + 1] : null;
                    const bodies = model ? [...model.querySelectorAll('message-content')].filter(visible) : [];
                    const reply = bodies.length === 1 ? bodies[0] : null;
                    const key = 'gemini:' + (user.closest('.conversation-container')?.id || user.id || i);
                    const actions = model && [...model.querySelectorAll('button[data-test-id="copy-button"], button[aria-label="Copy response" i], button[aria-label="Copia risposta" i], message-actions button')].some(visible);
                    const complete = !stop && reply !== null && actions && !model.matches('[aria-busy="true"]')
                        && !model.querySelector('message-content[aria-busy="true"], [aria-live][aria-busy="true"]');
                    return snapshot(key, userText.length === 1 ? userText[0] : null, reply, complete);
                }
                const modern = document.querySelectorAll('[data-virtualized-turn]');
                if (modern.length) {
                    const last = modern[modern.length - 1];
                    const keyed = last.matches('[data-turn-key]') ? [last] : [...last.querySelectorAll('[data-turn-key]')];
                    const id = keyed.length === 1 && keyed[0].getAttribute('data-turn-key');
                    if (!id) return snapshot(null, null, null, false);
                    const users = last.querySelectorAll('[data-conversation-role="user"] + [data-chatgpt-search-unit-key], [data-content-search-unit-key]:has(> [data-conversation-role="user"]) > [data-response-body]');
                    const replies = last.querySelectorAll('[data-content-search-unit-key]:has(> [data-conversation-role="assistant"]) > [data-response-body]');
                    const states = [...last.querySelectorAll('[data-talvt-turn-state]')];
                    if (last.hasAttribute('data-talvt-turn-state')) states.unshift(last);
                    const reply = replies.length === 1 ? replies[0] : null;
                    const complete = !stop && reply !== null && reply.getAttribute('aria-busy') !== 'true'
                        && states.length === 1 && states[0].getAttribute('data-talvt-turn-state') === 'complete';
                    return snapshot('modern:' + id, users.length === 1 ? users[0] : null, reply, complete);
                }
                const messages = [...document.querySelectorAll('[data-message-author-role="user"],[data-message-author-role="assistant"]')];
                const i = messages.findLastIndex(el => el.getAttribute('data-message-author-role') === 'user');
                const user = i >= 0 ? messages[i] : null;
                const reply = messages.length - i === 2 ? messages[i + 1] : null;
                const key = user ? 'classico:' + (user.getAttribute('data-message-id') || i) : 'classico:inizio';
                return snapshot(key, user, reply, !stop && reply !== null && reply.getAttribute('aria-busy') !== 'true');
            }
            """,
            new { url, origin, prompt, baseline, composerSelector, gemini, newGemini, allowNewPath });
        return result.Deserialize<Turn>()
            ?? throw new InvalidOperationException("Stato del turno non leggibile.");
    }

    private sealed record Turn(
        [property: JsonPropertyName("url")] string Url,
        [property: JsonPropertyName("key")] string? Key,
        [property: JsonPropertyName("userMatches")] bool UserMatches,
        [property: JsonPropertyName("reply")] string? Reply,
        [property: JsonPropertyName("complete")] bool Complete,
        [property: JsonPropertyName("draftMatches")] bool DraftMatches);
}
