using System.Text.Json;
using Microsoft.Playwright;

namespace PonteAI.Browser;

public static class ChatGptSelectorDiagnostics
{
    private static readonly BrowserSite Site = new(
        "ChatGPT", "https://chatgpt.com/", "#prompt-textarea",
        "[data-testid='send-button']", "[data-message-author-role='assistant']", "main h1",
        ConversationUrlPattern: "^/c/[A-Za-z0-9-]+/?$");

    public static async Task<string> CaptureAsync(
        IPage page, string expectedUrl, string expectedConversation, CancellationToken cancellationToken = default)
    {
        cancellationToken.ThrowIfCancellationRequested();
        if (Site.GetUrlConversation(expectedUrl) is not { } conversation
            || !string.Equals(conversation, expectedConversation, StringComparison.Ordinal)
            || !string.Equals(page.Url, expectedUrl, StringComparison.Ordinal))
        {
            throw new InvalidOperationException("Scheda o conversazione ChatGPT cambiata; diagnostica annullata.");
        }

        var result = await page.EvaluateAsync<JsonElement>(
            """
            expectedUrl => {
                if (location.href !== expectedUrl || location.origin !== 'https://chatgpt.com') {
                    throw new Error('Scheda o origine cambiata; diagnostica annullata.');
                }
                const visible = element => {
                    const rect = element.getBoundingClientRect();
                    const style = getComputedStyle(element);
                    return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
                };
                const describe = element => {
                    const id = element.getAttribute('data-testid') || '';
                    const role = element.getAttribute('data-message-author-role') || '';
                    const conversationRole = element.getAttribute('data-conversation-role') || '';
                    const turnState = element.getAttribute('data-talvt-turn-state') || '';
                    return {
                        tag: /^[A-Z0-9-]+$/.test(element.tagName) ? element.tagName : 'ALTRO',
                        testId: /^(conversation-turn-\d+|stop-button|copy-turn-action-button)$/.test(id) ? id : null,
                        authorRole: ['assistant', 'user', 'system', 'tool'].includes(role) ? role : null,
                        conversationRole: ['assistant', 'user', 'system', 'tool'].includes(conversationRole) ? conversationRole : null,
                        turnState: turnState ? (turnState === 'complete' ? 'complete' : 'altro') : null,
                        hasMessageId: element.hasAttribute('data-message-id'),
                        ariaBusy: element.getAttribute('aria-busy') === 'true',
                        visible: visible(element)
                    };
                };
                const collect = selector => {
                    const elements = [...document.querySelectorAll(selector)];
                    return { count: elements.length, last: elements.slice(-5).map(describe) };
                };
                const frames = [...document.querySelectorAll('iframe')].map(frame => {
                    let origin = 'assente';
                    const src = frame.getAttribute('src');
                    if (src) {
                        try {
                            origin = new URL(src, location.href).origin === location.origin ? 'stessa' : 'altra';
                        } catch {
                            origin = 'non valida';
                        }
                    }
                    return { origin, visible: visible(frame) };
                });
                const main = document.querySelector('main, [role="main"]');
                const tail = [...document.querySelectorAll('[data-virtualized-turn]')].slice(-3).map(turn => ({
                    keys: turn.querySelectorAll('[data-turn-key]').length + Number(turn.hasAttribute('data-turn-key')),
                    states: [...turn.querySelectorAll('[data-talvt-turn-state]')].map(describe),
                    roles: [...turn.querySelectorAll('[data-conversation-role]')].map(describe),
                    bodies: turn.querySelectorAll('[data-response-body]').length,
                    assistantBodies: turn.querySelectorAll('[data-content-search-unit-key]:has(> [data-conversation-role="assistant"]) > [data-response-body]').length,
                    userUnits: [...turn.querySelectorAll('[data-conversation-role="user"]')].map(role => ({
                        parentIsUnit: role.parentElement.hasAttribute('data-content-search-unit-key'),
                        children: [...role.parentElement.children].map(node => ({
                            tag: node.tagName,
                            attributes: node.getAttributeNames().filter(name => /^data-[a-z-]+$/.test(name))
                        }))
                    }))
                }));
                const composer = [...document.querySelectorAll('[contenteditable="true"], #prompt-textarea')].map(el => {
                    const form = el.closest('form');
                    return {
                        tag: el.tagName,
                        markdown: el.hasAttribute('data-composer-markdown'),
                        visible: visible(el),
                        hasDraft: !!(el.value ?? el.innerText ?? '').trim(),
                        inForm: !!form,
                        submit: form?.querySelectorAll('button[type="submit"],input[type="submit"]').length ?? 0,
                        buttons: [...(form ?? el.parentElement.parentElement.parentElement).querySelectorAll('button')].map(button => ({
                            submit: button.type === 'submit',
                            sendLabel: /^(send( (message|prompt))?|invia( (messaggio|prompt))?)$/i.test(button.getAttribute('aria-label') ?? ''),
                            stopLabel: /^(stop( (generating|response))?|interrompi( (generazione|risposta))?)$/i.test(button.getAttribute('aria-label') ?? ''),
                            testId: /^(send|stop)-button$/.test(button.dataset.testid ?? '') ? button.dataset.testid : null,
                            semanticAttributes: button.getAttributeNames().filter(name => /^(aria-|data-)[a-z-]+$/.test(name)),
                            submissionHint: [button.getAttribute('aria-label'), button.title, button.dataset.state, button.dataset.testid]
                                .some(value => /send|submit|invia/i.test(value ?? '')),
                            disabled: button.disabled || button.getAttribute('aria-disabled') === 'true',
                            visible: visible(button)
                        }))
                    };
                });
                const mainTags = {};
                for (const tag of ['article', 'button', 'div', 'form', 'h1', 'h2', 'p', 'textarea']) {
                    mainTags[tag] = main ? main.querySelectorAll(tag).length : 0;
                }
                return {
                    readyState: document.readyState,
                    bodyChildren: document.body ? document.body.children.length : 0,
                    main: collect('main, [role="main"]'),
                    mainTags,
                    editable: collect('[contenteditable="true"]'),
                    textareas: collect('textarea'),
                    forms: collect('form'),
                    input: collect('#prompt-textarea'),
                    user: collect('[data-message-author-role="user"]'),
                    assistant: collect('[data-message-author-role="assistant"]'),
                    turns: collect('[data-testid^="conversation-turn-"]'),
                    virtualizedTurns: collect('[data-virtualized-turn]'),
                    conversationRoles: collect('[data-conversation-role]'),
                    responseBodies: collect('[data-content-search-unit-key]:has(> [data-conversation-role="assistant"]) > [data-response-body]'),
                    turnStates: collect('[data-talvt-turn-state]'),
                    stop: collect('[data-testid="stop-button"]'),
                    send: collect('[data-testid="send-button"]'),
                    copy: collect('[data-testid="copy-turn-action-button"]'),
                    tail,
                    composer,
                    busy: collect('[aria-busy="true"]'),
                    testIds: document.querySelectorAll('[data-testid]').length,
                    shadowRoots: [...document.querySelectorAll('*')].filter(element => element.shadowRoot).length,
                    frames
                };
            }
            """,
            expectedUrl);

        cancellationToken.ThrowIfCancellationRequested();
        if (!string.Equals(page.Url, expectedUrl, StringComparison.Ordinal))
        {
            throw new InvalidOperationException("La conversazione è cambiata durante la diagnostica; risultato scartato.");
        }

        return JsonSerializer.Serialize(result, new JsonSerializerOptions { WriteIndented = true });
    }
}
