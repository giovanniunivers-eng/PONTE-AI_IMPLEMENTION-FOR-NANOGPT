/* Experimental ChatGPT DOM adapter. No bearer token ever enters this context. */
(function () {
  "use strict";
  const P = globalThis.OmniBridgeProtocol;
  const SETTLE_MS = 1600;
  let local = null;
  let busy = false;
  let interval = null;

  const wait = milliseconds => new Promise(resolve => setTimeout(resolve, milliseconds));
  const normalizeText = text => String(text || "").replace(/\r\n?/g, "\n").trim();
  const visible = element => Boolean(element && element.getClientRects().length &&
    getComputedStyle(element).visibility !== "hidden" && getComputedStyle(element).display !== "none");

  async function message(type, extra = {}, id = local && local.id) {
    const response = await chrome.runtime.sendMessage({type, sessionId: id, ...extra});
    if (!response || !response.ok) throw new Error(response && response.error || "Estensione non raggiungibile.");
    return response.data;
  }

  function assistantEntries() {
    const entries = [];
    const keys = new Set();
    for (const body of document.querySelectorAll('[data-message-author-role="assistant"]')) {
      const turn = body.closest('[data-testid^="conversation-turn-"]') || body.closest("article") || body;
      const key = turn.getAttribute("data-testid") || turn.getAttribute("data-turn-id") ||
        body.getAttribute("data-message-id");
      if (!key || keys.has(key)) continue;
      keys.add(key);
      entries.push({key, body, turn});
    }
    return entries;
  }

  function composer() {
    const element = document.querySelector('#prompt-textarea[contenteditable="true"]') ||
      document.querySelector("textarea#prompt-textarea");
    return visible(element) ? element : null;
  }

  function composerText(element) {
    return element instanceof HTMLTextAreaElement ? element.value : (element.innerText || element.textContent || "");
  }

  function isGenerating() {
    const stopSelectors = [
      'button[data-testid="stop-button"]',
      'button[aria-label="Stop generating"]',
      'button[aria-label="Interrompi generazione"]',
      '[data-is-streaming="true"]', '[data-state="streaming"]', '.result-streaming'
    ];
    return stopSelectors.some(selector => Array.from(document.querySelectorAll(selector)).some(visible));
  }

  function hasCompletionAction(entry) {
    // Positive evidence of a completed turn. A quiet DOM by itself is insufficient.
    return Array.from(entry.turn.querySelectorAll([
      'button[data-testid="copy-turn-action-button"]',
      'button[data-testid="good-response-turn-action-button"]',
      'button[data-testid="bad-response-turn-action-button"]'
    ].join(","))).some(button => visible(button) && !button.disabled);
  }

  function codeCandidates(entry) {
    const candidates = [];
    for (const pre of entry.turn.querySelectorAll("pre")) {
      const code = pre.querySelector("code");
      if (!code) continue;
      let tagged = [pre, code].some(element =>
        element.classList.contains("language-omnibridge") ||
        [element.getAttribute("data-language"), element.getAttribute("data-lang")]
          .some(language => language === "omnibridge"));
      if (!tagged) {
        tagged = Array.from(pre.querySelectorAll("span,div")).some(label =>
          !code.contains(label) && !label.contains(code) && label.childElementCount === 0 &&
          label.textContent.trim() === "omnibridge");
      }
      if (!tagged && pre.previousElementSibling) {
        tagged = pre.previousElementSibling.textContent.trim() === "omnibridge";
      }
      if (tagged) candidates.push(code.textContent);
    }
    return candidates;
  }

  function diagnostics() {
    const entries = assistantEntries();
    return {scope: P.conversationScope(location.href), editor: Boolean(composer()),
      assistantTurns: entries.length, generating: isGenerating(),
      completedTurns: entries.filter(hasCompletionAction).length};
  }

  function clearLocal() {
    if (interval !== null) clearInterval(interval);
    interval = null;
    local = null;
  }

  async function pause(reason) {
    if (!local) return;
    const id = local.id;
    clearLocal();
    try { await message("PAGE_PAUSE", {reason}, id); } catch (_) { /* Fail closed locally. */ }
  }

  function sentInConversation(text) {
    const target = normalizeText(text);
    return Array.from(document.querySelectorAll('[data-message-author-role="user"]')).some(element =>
      normalizeText(element.innerText || element.textContent) === target);
  }

  function insertComposer(element, text) {
    if (normalizeText(composerText(element))) throw new Error("Il campo messaggio contiene già una bozza.");
    element.focus();
    if (element instanceof HTMLTextAreaElement) {
      const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set;
      setter.call(element, text);
      element.dispatchEvent(new Event("input", {bubbles: true}));
    } else {
      // execCommand lets the editor's own input handlers update its model.
      // Do not set innerHTML/textContent behind React/ProseMirror's back.
      const selection = getSelection();
      const range = document.createRange();
      range.selectNodeContents(element);
      selection.removeAllRanges();
      selection.addRange(range);
      if (!document.execCommand("insertText", false, text))
        throw new Error("L'editor non supporta l'inserimento richiesto. Copia il risultato dal popup.");
    }
    if (normalizeText(composerText(element)) !== normalizeText(text))
      throw new Error("Il testo inserito non coincide con il risultato. Controlla la bozza.");
  }

  async function deliver(state) {
    if (!local || !state.session || !state.session.delivery) return;
    const id = local.id;
    const delivery = state.session.delivery;
    if (delivery.stage === "drafted") {
      if (sentInConversation(delivery.text))
        await message("DELIVERY_CONFIRMED", {requestId: delivery.requestId}, id);
      return;
    }
    if (delivery.stage !== "ready") {
      await pause("Invio precedente di esito incerto: controlla la conversazione. Risultato disponibile nel popup.");
      return;
    }
    const editor = composer();
    if (!editor || normalizeText(composerText(editor)) || isGenerating()) {
      await pause("Risultato pronto, ma il campo messaggio è occupato o non riconosciuto. Copialo dal popup.");
      return;
    }
    await message("CLAIM_DELIVERY", {requestId: delivery.requestId}, id);
    if (!local || local.id !== id) return;
    insertComposer(editor, delivery.text);
    if (!state.session.autoSend) {
      await message("DELIVERY_DRAFTED", {requestId: delivery.requestId}, id);
      return;
    }
    // Give the editor time to enable its send control; never press a generic Enter.
    await wait(150);
    if (!local || local.id !== id || P.conversationScope(location.href) !== local.scope) return;
    await message("MAY_SEND", {requestId: delivery.requestId}, id);
    const sendButton = document.querySelector('button[data-testid="send-button"]');
    if (!local || local.id !== id) return;
    if (!visible(sendButton) || sendButton.disabled || sendButton.getAttribute("aria-disabled") === "true" ||
        isGenerating() || normalizeText(composerText(editor)) !== normalizeText(delivery.text))
      throw new Error("Pulsante Invia non disponibile o bozza modificata. Nessun tentativo automatico aggiuntivo.");
    sendButton.click();
    const deadline = Date.now() + 5000;
    while (local && local.id === id && Date.now() < deadline) {
      if (sentInConversation(delivery.text)) {
        await message("DELIVERY_CONFIRMED", {requestId: delivery.requestId}, id);
        return;
      }
      await wait(200);
    }
    if (local && local.id === id)
      await pause("Invio non confermato dal messaggio nella conversazione. Controlla prima di inviare ancora.");
  }

  async function tick() {
    if (!local || !local.active || busy) return;
    busy = true;
    const id = local.id;
    try {
      if (P.conversationScope(location.href) !== local.scope) {
        await pause("Conversazione cambiata: sessione terminata.");
        return;
      }
      let state = await message("SESSION_STATE", {}, id);
      if (!local || local.id !== id) return;
      if (!state.session || !["active", "awaiting_user"].includes(state.session.status)) {
        clearLocal();
        return;
      }
      if (state.session.pending) {
        state = await message("POLL_JOB", {}, id);
        if (!local || local.id !== id) return;
      }
      if (state.session.delivery) {
        await deliver(state);
        return;
      }
      if (state.session.pending || state.session.status !== "active") return;
      const allEntries = assistantEntries();
      const fresh = allEntries.filter(entry => !local.baseline.has(entry.key) && !local.consumed.has(entry.key));
      if (fresh.length > 1) {
        await pause("Più risposte nuove rilevate: selezione ambigua. Nessun comando eseguito.");
        return;
      }
      if (fresh.length === 0) return;
      const entry = fresh[0];
      const text = entry.body.textContent;
      if (isGenerating() || !hasCompletionAction(entry)) {
        local.candidate = null;
        return;
      }
      if (!local.candidate || local.candidate.key !== entry.key || local.candidate.text !== text) {
        local.candidate = {key: entry.key, text, since: Date.now()};
        return;
      }
      if (Date.now() - local.candidate.since < SETTLE_MS) return;
      const command = P.parseCandidates(codeCandidates(entry));
      local.consumed.add(entry.key);
      local.candidate = null;
      if (!command || command.action === "done") {
        await message("FINISH", {summary: command ? command.summary :
          "Risposta terminata senza altri comandi omnibridge."}, id);
        clearLocal();
        return;
      }
      await message("SUBMIT", {command}, id);
    } catch (error) {
      if (local && local.id === id) await pause(error.message || "Errore nella pagina: sessione in pausa.");
    } finally { busy = false; }
  }

  chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    if (sender.id !== chrome.runtime.id || !request) return false;
    if (request.type === "PAGE_DIAGNOSTICS") {
      sendResponse(diagnostics());
      return false;
    }
    if (request.type === "PREPARE_SESSION") {
      clearLocal();
      const session = request.session;
      const info = diagnostics();
      const entries = assistantEntries();
      const latestComplete = entries.length > 0 && hasCompletionAction(entries[entries.length - 1]);
      if (!session || info.scope !== session.scope || !info.editor || info.generating || !latestComplete) {
        sendResponse({ready: false, error:
          "Apri una conversazione con una risposta conclusa, attendi la fine della generazione e verifica il campo messaggio."});
        return false;
      }
      local = {id: session.id, scope: session.scope, active: false,
        baseline: new Set(entries.map(entry => entry.key)), consumed: new Set(), candidate: null};
      sendResponse({ready: true});
      return false;
    }
    if (request.type === "ACTIVATE_SESSION") {
      if (!local || local.id !== request.sessionId) {
        sendResponse({ready: false});
        return false;
      }
      local.active = true;
      interval = setInterval(tick, 1000);
      sendResponse({ready: true});
      return false;
    }
    if (request.type === "SESSION_STOPPED") {
      if (local && local.id === request.sessionId) clearLocal();
      sendResponse({ready: true});
      return false;
    }
    return false;
  });

  // SPA URL changes also need a local stop; the worker independently watches tabs.
  addEventListener("popstate", () => {
    if (local && P.conversationScope(location.href) !== local.scope)
      pause("Navigazione nella conversazione: sessione terminata.");
  });
})();
