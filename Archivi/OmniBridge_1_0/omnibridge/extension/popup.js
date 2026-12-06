"use strict";
const $ = id => document.getElementById(id);
let lastState = null;
let working = false;

async function request(type, fields = {}) {
  const response = await chrome.runtime.sendMessage({type, ...fields});
  if (!response || !response.ok) throw new Error(response && response.error || "Estensione non raggiungibile.");
  return response.data;
}

function feedback(text, error = false) {
  $("feedback").textContent = text;
  $("feedback").className = error ? "error" : "success";
}

function render(state) {
  lastState = state;
  $("extension-id").value = chrome.runtime.id;
  $("server").textContent = state.server ?
    `Collegato. Cartella: ${state.server.workspace}\nLinguaggi: ${state.server.languages.join(", ")}.` : "Server non collegato.";
  const session = state.session;
  const labels = {arming: "Preparazione", active: "Attiva", awaiting_user: "Attende il tuo invio",
    paused: "In pausa", stopped: "Fermata", done: "Terminata"};
  if (session) {
    const remaining = Math.max(0, Math.ceil((session.expiresAt - Date.now()) / 60000));
    $("status").textContent = `${labels[session.status] || session.status} · ${session.steps}/${session.maxSteps} esecuzioni\n` +
      (session.status === "active" || session.status === "awaiting_user" ? `${remaining} minuti residui\n` : "") +
      session.reason + (session.pending ? `\nJob: ${session.pending.requestId}\nStato job: ${session.pending.status}` : "");
  } else $("status").textContent = "Nessuna sessione avviata.";
  const live = session && ["arming", "active", "awaiting_user"].includes(session.status);
  $("arm").disabled = working || !state.connected || Boolean(live) || Boolean(session && session.pending);
  $("stop").disabled = working || (!live && !(session && session.pending));
  $("connect").disabled = working || Boolean(live);
  const result = session && session.lastResult;
  $("copy-result").disabled = working || !result;
  $("result-details").hidden = !result;
  $("result").textContent = result ? result.text : "";
}

async function action(operation, successText = "") {
  if (working) return;
  working = true;
  if (lastState) render(lastState);
  feedback("");
  try {
    const state = await operation();
    if (state && typeof state.connected === "boolean") render(state);
    if (successText) feedback(successText);
  } catch (error) { feedback(error.message, true); }
  finally {
    working = false;
    if (lastState) render(lastState);
  }
}

$("connect").addEventListener("click", () => action(async () => {
  const token = $("token").value.trim();
  $("token").value = "";
  return request("VERIFY_TOKEN", {token});
}, "Server verificato. Il token sarà dimenticato quando termina la sessione del browser."));

$("arm").addEventListener("click", () => action(() => request("ARM", {
  maxSteps: Number($("steps").value), minutes: Number($("minutes").value),
  autoSend: $("auto-send").checked
}), "Sessione avviata. Torna alla chat e invia il compito."));

$("stop").addEventListener("click", () => action(() => request("STOP")));
$("refresh").addEventListener("click", () => action(() => request("GET_STATUS")));
$("check-page").addEventListener("click", () => action(async () => {
  const page = await request("CHECK_PAGE");
  feedback(`Editor: ${page.editor ? "riconosciuto" : "non riconosciuto"}; ` +
    `${page.assistantTurns} risposte, ${page.completedTurns} concluse; ` +
    `generazione ${page.generating ? "in corso" : "ferma"}.`, !page.editor || page.generating || page.completedTurns === 0);
}));
$("copy-result").addEventListener("click", () => action(async () => {
  const result = lastState && lastState.session && lastState.session.lastResult;
  if (!result) throw new Error("Nessun risultato disponibile.");
  try { await navigator.clipboard.writeText(result.text); }
  catch (_) { throw new Error("Copia automatica non disponibile. Apri «Ultimo risultato» e seleziona il testo."); }
  feedback("Risultato copiato.");
}));

action(() => request("GET_STATUS"));
