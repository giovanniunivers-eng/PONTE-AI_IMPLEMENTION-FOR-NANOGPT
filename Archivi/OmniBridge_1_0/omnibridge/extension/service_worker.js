"use strict";
importScripts("protocol.js");
const P = OmniBridgeProtocol;
const BASE = "http://127.0.0.1:8000";
const CONFIG = "omnibridge_config";
const SESSION = "omnibridge_session";
const EXPIRY_ALARM = "omnibridge_expiry";
const LIVE = new Set(["arming", "active", "awaiting_user"]);
const storageReady = chrome.storage.session.setAccessLevel({accessLevel: "TRUSTED_CONTEXTS"});
let queue = Promise.resolve();

function serial(operation) {
  const current = queue.then(async () => { await storageReady; return operation(); });
  queue = current.catch(() => undefined);
  return current;
}

async function readState() {
  const stored = await chrome.storage.session.get([CONFIG, SESSION]);
  return {config: stored[CONFIG] || null, session: stored[SESSION] || null};
}

async function saveSession(session) {
  await chrome.storage.session.set({[SESSION]: session});
}

function publicState(config, session) {
  return {
    connected: Boolean(config),
    server: config ? {workspace: config.workspace, languages: config.languages,
      serverId: config.serverId} : null,
    session: session ? {
      id: session.id, tabId: session.tabId, scope: session.scope, status: session.status,
      reason: session.reason, steps: session.steps, maxSteps: session.maxSteps,
      expiresAt: session.expiresAt, autoSend: session.autoSend,
      pending: session.pending ? {requestId: session.pending.requestId,
        status: session.pending.status, cancelRequested: Boolean(session.pending.cancelRequested)} : null,
      delivery: session.delivery || null, lastResult: session.lastResult || null
    } : null
  };
}

async function api(config, path, method = "GET", payload) {
  if (!config || !config.token) throw new Error("Collega prima il server dal popup.");
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 5000);
  try {
    const response = await fetch(BASE + path, {
      method, headers: {Authorization: "Bearer " + config.token,
        ...(method === "POST" ? {"Content-Type": "application/json"} : {})},
      ...(method === "POST" ? {body: JSON.stringify(payload === undefined ? {} : payload)} : {}),
      credentials: "omit", cache: "no-store", redirect: "error", signal: controller.signal
    });
    if (!response.ok) {
      const error = new Error(response.status === 401 ? "Token non valido: ricollega il server." :
        `Il server ha risposto HTTP ${response.status}.`);
      error.httpStatus = response.status;
      throw error;
    }
    const text = await response.text();
    // JSON may encode every output byte as a six-character Unicode escape.
    if (text.length > 524288) throw new Error("Risposta del server troppo grande.");
    try { return JSON.parse(text); }
    catch (_) { throw new Error("Il server non ha restituito JSON valido."); }
  } catch (error) {
    if (error.name === "AbortError") throw new Error("Il server non ha risposto entro 5 secondi.");
    if (error instanceof TypeError) throw new Error("Server locale non raggiungibile.");
    throw error;
  } finally { clearTimeout(timer); }
}

function checkHealth(value) {
  if (!value || value.status !== "active" || typeof value.server_id !== "string" ||
      typeof value.workspace !== "string" || !Array.isArray(value.languages) ||
      !value.languages.every(language => ["python", "powershell", "bash"].includes(language))) {
    throw new Error("La risposta /health non corrisponde al server OmniBridge previsto.");
  }
  return value;
}

async function tellTab(session, message) {
  let timer;
  try {
    return await Promise.race([
      chrome.tabs.sendMessage(session.tabId, message, {frameId: 0}),
      new Promise(resolve => { timer = setTimeout(() => resolve(null), 2000); })
    ]);
  } catch (_) { return null; }
  finally { clearTimeout(timer); }
}

function consumeSnapshot(session, raw, makeDelivery = true) {
  const snapshot = P.normalizeSnapshot(raw, session.pending.requestId);
  session.pending.status = snapshot.status;
  session.pending.failures = 0;
  if (P.isTerminal(snapshot.status)) {
    const text = P.formatResult(snapshot);
    session.seen[snapshot.request_id].status = snapshot.status;
    session.lastResult = {requestId: snapshot.request_id, text, status: snapshot.status};
    session.pending = null;
    if (makeDelivery && session.status === "active") {
      session.delivery = {requestId: snapshot.request_id, text, stage: "ready"};
      session.reason = "Risultato pronto per la conversazione.";
    }
  }
}

async function stopSession(config, session, reason, status = "stopped") {
  if (!session) return;
  session.status = status;
  session.reason = reason;
  if (session.delivery && session.delivery.stage === "claimed") session.delivery.stage = "uncertain";
  if (session.pending) session.pending.cancelRequested = true;
  await saveSession(session);
  await chrome.alarms.clear(EXPIRY_ALARM);
  if (session.pending) {
    try {
      const snapshot = await api(config, "/jobs/" + session.pending.requestId + "/cancel", "POST", {});
      consumeSnapshot(session, snapshot, false);
    } catch (error) {
      session.reason += " Interruzione da verificare: " + error.message;
    }
    await saveSession(session);
  }
  // An unresponsive page must never delay cancellation of the local process.
  await tellTab(session, {type: "SESSION_STOPPED", sessionId: session.id, reason});
}

async function poll(config, session, makeDelivery = true) {
  if (!session.pending) return;
  try {
    const raw = await api(config, "/jobs/" + session.pending.requestId);
    consumeSnapshot(session, raw, makeDelivery);
  } catch (error) {
    session.pending.failures = (session.pending.failures || 0) + 1;
    if (error.httpStatus === 404) {
      session.pending.status = "unknown";
      await stopSession(config, session,
        "Job non trovato: esito della richiesta incerto. Il codice non viene ritrasmesso.", "paused");
    } else if (error.httpStatus === 401 || session.pending.failures >= 3) {
      await stopSession(config, session, "Impossibile verificare il job. " + error.message, "paused");
    } else session.reason = "Verifica del job da ripetere. " + error.message;
  }
  await saveSession(session);
}

function trustedPopup(sender) {
  return sender.id === chrome.runtime.id && !sender.tab &&
    sender.url === chrome.runtime.getURL("popup.html");
}

function checkContent(sender, session, message) {
  if (sender.id !== chrome.runtime.id || !sender.tab || sender.frameId !== 0 || !session ||
      sender.tab.id !== session.tabId ||
      (message.type !== "PAGE_PAUSE" && P.conversationScope(sender.url) !== session.scope) ||
      message.sessionId !== session.id) throw new Error("Messaggio fuori dalla sessione autorizzata.");
}

async function activeConversation() {
  const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
  const scope = tab && P.conversationScope(tab.url);
  if (!tab || !Number.isInteger(tab.id) || !scope)
    throw new Error("Apri una conversazione ChatGPT già salvata, con /c/ nell'indirizzo.");
  return {tabId: tab.id, scope};
}

async function hashPayload(command) {
  const bytes = new TextEncoder().encode(JSON.stringify(P.requestBody(command)));
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, "0")).join("");
}

async function popupMessage(message, state) {
  let {config, session} = state;
  if (message.type === "GET_STATUS") {
    if (session && session.pending && !LIVE.has(session.status)) await poll(config, session, false);
    return publicState(config, session);
  }
  if (message.type === "VERIFY_TOKEN") {
    if (typeof message.token !== "string" || !/^[A-Za-z0-9_-]{32,256}$/.test(message.token))
      throw new Error("Incolla il token completo mostrato dal server.");
    if (session && LIVE.has(session.status)) throw new Error("Ferma la sessione prima di cambiare token.");
    const health = checkHealth(await api({token: message.token}, "/health"));
    config = {token: message.token, serverId: health.server_id, workspace: health.workspace,
      languages: health.languages};
    if (session && state.config && state.config.serverId !== config.serverId) {
      session.status = "stopped";
      session.reason = "Il server è cambiato: nessuna richiesta precedente verrà ripetuta.";
      if (session.pending) session.pending = null;
      session.delivery = null;
      await saveSession(session);
    }
    await chrome.storage.session.set({[CONFIG]: config});
    return publicState(config, session);
  }
  if (message.type === "CHECK_PAGE") {
    const target = await activeConversation();
    const result = await tellTab(target, {type: "PAGE_DIAGNOSTICS"});
    if (!result) throw new Error("Estensione non collegata alla pagina: ricarica la scheda ChatGPT.");
    return result;
  }
  if (message.type === "STOP") {
    await stopSession(config, session, "Sessione fermata dal popup.");
    return publicState(config, session);
  }
  if (message.type !== "ARM") throw new Error("Operazione del popup non riconosciuta.");
  if (!config) throw new Error("Collega prima il server.");
  if (session && LIVE.has(session.status)) throw new Error("Esiste già una sessione attiva: fermala prima.");
  if (session && session.pending) {
    await poll(config, session, false);
    if (session.pending) throw new Error("Verifica il job precedente prima di avviare una nuova sessione.");
  }
  if (!Number.isInteger(message.maxSteps) || message.maxSteps < 1 || message.maxSteps > 20 ||
      !Number.isInteger(message.minutes) || message.minutes < 1 || message.minutes > 30 ||
      typeof message.autoSend !== "boolean") throw new Error("Limiti della sessione non validi.");
  const health = checkHealth(await api(config, "/health"));
  if (health.server_id !== config.serverId) throw new Error("Il server è cambiato: collega il nuovo token.");
  const target = await activeConversation();
  session = {id: crypto.randomUUID(), ...target, status: "arming", reason: "Preparazione della pagina.",
    steps: 0, maxSteps: message.maxSteps, expiresAt: Date.now() + message.minutes * 60000,
    autoSend: message.autoSend, pending: null, delivery: null, lastResult: null, seen: {}};
  await saveSession(session);
  const ready = await tellTab(session, {type: "PREPARE_SESSION", session: publicState(config, session).session});
  if (!ready || !ready.ready) {
    await stopSession(config, session, ready && ready.error ? ready.error :
      "Pagina non raggiungibile: ricarica la scheda ChatGPT.", "paused");
    throw new Error(session.reason);
  }
  session.status = "active";
  session.reason = "Sessione avviata. Invia ora la richiesta a ChatGPT.";
  await saveSession(session);
  await chrome.alarms.create(EXPIRY_ALARM, {when: session.expiresAt});
  const activated = await tellTab(session, {type: "ACTIVATE_SESSION", sessionId: session.id});
  if (!activated || !activated.ready) {
    await stopSession(config, session, "Attivazione della pagina non riuscita.", "paused");
    throw new Error(session.reason);
  }
  return publicState(config, session);
}

async function contentMessage(message, sender, state) {
  const {config, session} = state;
  checkContent(sender, session, message);
  if (LIVE.has(session.status) && Date.now() >= session.expiresAt)
    await stopSession(config, session, "Durata massima della sessione raggiunta.");
  if (message.type === "SESSION_STATE") return publicState(config, session);
  if (message.type === "PAGE_PAUSE") {
    const reason = typeof message.reason === "string" ? message.reason.slice(0, 500) : "Pagina in pausa.";
    await stopSession(config, session, reason, "paused");
    return publicState(config, session);
  }
  if (!LIVE.has(session.status)) throw new Error("La sessione non è più attiva.");
  if (message.type === "POLL_JOB") {
    await poll(config, session);
    return publicState(config, session);
  }
  if (message.type === "CLAIM_DELIVERY") {
    if (!session.delivery || session.delivery.requestId !== message.requestId || session.delivery.stage !== "ready")
      throw new Error("Risultato già preso in carico o non disponibile.");
    session.delivery.stage = "claimed";
    await saveSession(session);
    return publicState(config, session);
  }
  if (message.type === "MAY_SEND") {
    if (session.status !== "active" || !session.autoSend || !session.delivery ||
        session.delivery.stage !== "claimed" || session.delivery.requestId !== message.requestId)
      throw new Error("Invio automatico non autorizzato per questo risultato.");
    return {allowed: true};
  }
  if (message.type === "DELIVERY_DRAFTED" || message.type === "DELIVERY_CONFIRMED") {
    if (!session.delivery || session.delivery.requestId !== message.requestId ||
        !["claimed", "drafted"].includes(session.delivery.stage)) throw new Error("Consegna non riconosciuta.");
    if (message.type === "DELIVERY_DRAFTED") {
      session.delivery.stage = "drafted";
      session.status = "awaiting_user";
      session.reason = "Risultato in bozza: invialo manualmente per proseguire.";
    } else {
      session.delivery.stage = "sent";
      session.delivery = null;
      session.status = "active";
      session.reason = "Risultato inviato; attendo la risposta di ChatGPT.";
    }
    await saveSession(session);
    return publicState(config, session);
  }
  if (message.type === "FINISH") {
    if (session.pending || session.delivery) throw new Error("Esiste ancora un risultato da gestire.");
    const reason = typeof message.summary === "string" ? message.summary.slice(0, 2000) : "Task terminato.";
    await stopSession(config, session, reason, "done");
    return publicState(config, session);
  }
  if (message.type !== "SUBMIT") throw new Error("Operazione della pagina non riconosciuta.");
  if (session.status !== "active") throw new Error("Invia prima il risultato in bozza.");
  const command = P.parsePayload(message.command);
  if (command.action === "done") throw new Error("Usa FINISH per terminare la sessione.");
  if (!config.languages.includes(command.language)) throw new Error("Linguaggio non abilitato nel server.");
  const fingerprint = await hashPayload(command);
  const previous = session.seen[command.request_id];
  if (previous) {
    if (previous.fingerprint !== fingerprint) {
      await stopSession(config, session, "UUID riutilizzato con codice diverso.", "paused");
      throw new Error("UUID riutilizzato con codice diverso.");
    }
    return publicState(config, session); // No POST for duplicate messages.
  }
  if (session.pending || session.delivery) throw new Error("Attendi il risultato del comando precedente.");
  if (session.steps >= session.maxSteps) {
    await stopSession(config, session, "Numero massimo di esecuzioni raggiunto.");
    return publicState(config, session);
  }
  session.steps += 1;
  session.seen[command.request_id] = {fingerprint, status: "submitting"};
  session.pending = {requestId: command.request_id, status: "submitting", failures: 0};
  session.reason = "Esecuzione locale richiesta.";
  // Persist BEFORE POST: if the worker dies, recovery only does GET with this UUID.
  await saveSession(session);
  try {
    const snapshot = await api(config, "/jobs", "POST", P.requestBody(command));
    consumeSnapshot(session, snapshot);
  } catch (error) {
    session.reason = "Verifico l'esito senza ritrasmettere il codice. " + error.message;
    await poll(config, session);
  }
  await saveSession(session);
  return publicState(config, session);
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!message || typeof message.type !== "string" || sender.id !== chrome.runtime.id) return false;
  serial(async () => {
    const state = await readState();
    return trustedPopup(sender) ? popupMessage(message, state) : contentMessage(message, sender, state);
  }).then(data => sendResponse({ok: true, data}), error => sendResponse({ok: false, error: error.message}));
  return true;
});

chrome.alarms.onAlarm.addListener(alarm => {
  if (alarm.name !== EXPIRY_ALARM) return;
  serial(async () => {
    const {config, session} = await readState();
    if (session && LIVE.has(session.status) && Date.now() >= session.expiresAt)
      await stopSession(config, session, "Durata massima della sessione raggiunta.");
  }).catch(() => undefined);
});

chrome.tabs.onRemoved.addListener(tabId => {
  serial(async () => {
    const {config, session} = await readState();
    if (session && session.tabId === tabId && LIVE.has(session.status))
      await stopSession(config, session, "Scheda chiusa: sessione terminata.");
  }).catch(() => undefined);
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (changeInfo.status !== "loading" && !changeInfo.url) return;
  serial(async () => {
    const {config, session} = await readState();
    if (session && session.tabId === tabId && LIVE.has(session.status) &&
        (changeInfo.status === "loading" || P.conversationScope(changeInfo.url) !== session.scope))
      await stopSession(config, session, "Navigazione o ricarica della pagina: sessione terminata.");
  }).catch(() => undefined);
});
