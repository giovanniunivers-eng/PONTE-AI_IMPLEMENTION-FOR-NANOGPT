'use strict';

const {createHash} = require('node:crypto');
const readline = require('node:readline');
const hash = value => createHash('sha256').update(value).digest('hex');
const normalize = value => String(value ?? '').replace(/\r\n?/g, '\n').replace(/\u00a0/g, ' ').trim();
const delay = milliseconds => new Promise(resolve => setTimeout(resolve, milliseconds));
const browsers = new Map();

async function chosenPage(matches, id) {
  if (id === undefined || id === null) {
    if (matches.length === 1) return matches[0];
    throw Error('Scegli la scheda dalla cartella Servizi del ponte');
  }
  if (typeof id !== 'string' || !id.trim()) throw Error('Identificativo della scheda del ponte non valido.');
  for (const page of matches) {
    if (page.isClosed()) continue;
    const cdp = await page.context().newCDPSession(page);
    try {
      const {targetInfo} = await cdp.send('Target.getTargetInfo');
      if (targetInfo.targetId === id) return page;
    } finally { await cdp.detach().catch(() => {}); }
  }
  throw Error('La scheda scelta e cambiata. Usa Collega nella cartella Servizi.');
}

function resolveEndpoint(req, port) {
  if (port !== 9222 && port !== 9223) {
    throw Error('Porta Chrome locale non valida.');
  }
  if (req.browser_id === undefined || req.browser_id === null) {
    return 'http://127.0.0.1:' + port;
  }
  const expected = req.browser_id;
  if (typeof expected !== 'string' || /[\s\\?#@]/.test(expected)) {
    throw Error('Identita della sessione Chrome non valida.');
  }
  let endpoint;
  try {
    endpoint = new URL(expected);
  } catch {
    throw Error('Endpoint della sessione Chrome non valido.');
  }
  if (
    endpoint.protocol !== 'ws:' ||
    !['127.0.0.1', 'localhost', '[::1]'].includes(endpoint.hostname) ||
    endpoint.port !== String(port) ||
    endpoint.username ||
    endpoint.password ||
    endpoint.search ||
    endpoint.hash ||
    !/^\/devtools\/browser\/[A-Za-z0-9_-]+$/.test(endpoint.pathname)
  ) {
    throw Error(
      'Endpoint Chrome diverso dalla sessione locale conservata.'
    );
  }
  return endpoint.href;
}

async function withPage(req, room, action) {
  if (req?.op !== 'read' && req?.op !== 'send') {
    throw Error('Operazione del ponte sconosciuta.');
  }
  const wanted = room(req.url);
  const port = req.cdp_port ?? 9222;
  if (port !== 9222 && port !== 9223) {
    throw Error('Usa la porta locale Chrome 9222 o 9223.');
  }

  const endpoint = resolveEndpoint(req, port);
  let browser = browsers.get(endpoint);
  if (!browser?.isConnected()) {
    const {chromium} = require('./browser/node_modules/playwright-core');
    try {
      browser = await chromium.connectOverCDP(
        endpoint, {timeout: 15000}
      );
    } catch (cause) {
      const detail = String(cause?.message ?? 'timeout del collegamento')
        .split(/\r?\n/, 1)[0].slice(0, 220);
      throw Error(
        'Chrome del ponte non ha completato l’aggancio CDP sulla porta locale ' + port + ': ' + detail,
        {cause}
      );
    }
    browsers.set(endpoint, browser);
  }

  const matches = browser.contexts()
    .flatMap(context => context.pages())
    .filter(page => {
      try {
        return room(page.url()) === wanted;
      } catch {
        return false;
      }
    });
  const page = await chosenPage(matches, req.scheda);
  const url = page.url();
  if (room(url) !== wanted) {
    throw Error('La conversazione scelta e cambiata.');
  }
  return action(page, url);
}

async function read(page, url, site, select) {
  const capture = `({url, selectors}) => {
    if (location.href !== url) throw Error('La conversazione scelta è cambiata.');
    const visible = node => node && node.getClientRects().length > 0 && getComputedStyle(node).visibility === 'visible';
    const all = (query, scope = document) => [...scope.querySelectorAll(query)].filter(visible);
    const text = node => (node?.innerText ?? '').trim();
    const composer = all(selectors.input);
    const attachmentSelector = selectors.attachment || '[data-test-id="attachment-chip"], [data-testid="attachment-chip"], attachment-chip, uploader-file-preview, [contenteditable="false"] img';
    const draft = composer.some(node => {
      const scope = node.closest('form, input-container, .input-area-container, [data-testid="composer"]');
      return (node.value ?? node.innerText ?? '').trim() ||
        scope?.querySelector(attachmentSelector);
    });
    const stopActive = all(selectors.stop).length !== 0;
    const turn = (${select})(all, text);
    const busyNodes = all('[aria-busy="true"]');
    const statusBlockers = all(
      '[data-turn-status="streaming"], [data-response-status="streaming"], ' +
      '[data-generation-state="generating"], [data-streaming="true"]'
    );
    const settledGeminiMarker = turn.idleCandidate && busyNodes.length === 1 &&
      busyNodes[0].matches('.markdown.markdown-main-panel[aria-live="polite"]');
    const generating = stopActive || statusBlockers.length !== 0 ||
      (busyNodes.length !== 0 && !settledGeminiMarker);
    const editor = composer[0];
    const idleCandidate = turn.idleCandidate && !stopActive && document.visibilityState === 'visible' &&
      composer.length === 1 && editor.isContentEditable &&
      !editor.closest('[aria-busy="true"], [aria-disabled="true"], fieldset:disabled');
    return {...turn, draft, composer_count: composer.length, generating, busy: stopActive || turn.busy, idleCandidate};
  }`;
  const args = JSON.stringify({url, selectors: site});
  const data = await page.evaluate(`(${capture})(${args})`);
  return makeSnapshot(data, site.confirmationText);
}

function makeSnapshot({user, answer, complete, busy, generating, draft, count, composer_count, idleCandidate}, confirmationText = normalize) {
  const userText = normalize(user?.text);
  const identityText = confirmationText(userText);
  const userKey = identityText && user?.id ? hash(user.id + '\n' + identityText) : null;
  const answerText = normalize(answer);
  const visible = Boolean(userKey && answerText);
  const paired = visible && complete && !busy;
  const visibleKey = visible ? hash(userKey + '\n' + answerText) : null;
  return {
    user_text: userText, user_key: userKey, user_sequence: user?.sequence ?? null, response_user_key: paired ? userKey : null,
    key: paired ? visibleKey : 'empty',
    text: paired ? answerText : '', busy: Boolean(busy || (userKey && !paired)),
    generating: Boolean(generating), draft: Boolean(draft),
    visible_text: visible ? answerText : '', visible_response_user_key: visible ? userKey : null,
    visible_key: visibleKey, idle_candidate: Boolean(visible && idleCandidate && !busy && !paired),
    count: count || 0, composer_count: composer_count ?? 0,
    user_is_bridge: /^(?:Hai detto\s*)?(?:PONTE_|Manuel avvia un NUOVO|Manuel chiede ORA|PROTOCOLLO PONTE|Ingegner Gemini, resto in attesa)/i.test(userText)
  };
}

async function sendConfirmed(page, url, req, site, readSnapshot, wire = normalize, confirmationMs = 15000, readAfterSend = readSnapshot) {
  const text = normalize(req.text);
  if (typeof req.text !== 'string' || !text) throw Error('Il messaggio del ponte è vuoto.');
  const confirmationText = site.confirmationText ?? normalize;
  const expected = confirmationText(text);
  const before = await readSnapshot();
  const requiresSequence = before.user_key && (site.requireNewSequence || confirmationText(before.user_text) === expected);
  const permitsIdle = state => site.allowStableIdle && state.idle_candidate && state.user_key &&
    state.user_key === req.previous_user && state.visible_response_user_key === state.user_key &&
    typeof req.allow_settled_key === 'string' && req.allow_settled_key === state.visible_key;
  const permitsPendingReminder = (state, allowSubmittedDraft = false) => site.allowPendingReminder && req.allow_pending_reminder === true &&
    state.user_key && state.user_key === req.previous_user && state.generating === false && (!state.draft || allowSubmittedDraft) &&
    state.response_user_key !== state.user_key &&
    !(state.visible_response_user_key === state.user_key && typeof state.visible_text === 'string' && state.visible_text.trim());
  const usingIdle = before.busy && permitsIdle(before);
  const usingPendingReminder = before.busy && permitsPendingReminder(before);
  if ((before.busy && !usingIdle && !usingPendingReminder) || before.key !== req.baseline ||
      (Object.hasOwn(req, 'previous_user') && before.user_key !== req.previous_user)) {
    throw Error('Il turno della conversazione è cambiato o il servizio sta ancora rispondendo.');
  }
  const input = page.locator(site.input).filter({visible: true});
  if (await input.count() !== 1) throw Error('Il compositore è assente o ambiguo.');
  const submitted = wire(text);
  if (page.url() !== url) throw Error('La conversazione scelta è cambiata.');
  const draft = await input.evaluate((element, {submitted, attachmentSelector, collapseWhitespace}) => {
    const scope = element.closest('form, input-container, .input-area-container, [data-testid="composer"]');
    const current = element.value ?? element.innerText ?? '';
    const clean = value => {
      const normalized = String(value ?? '').replace(/\r\n?/g, '\n').replace(/\u00a0/g, ' ').trim();
      return collapseWhitespace ? normalized.replace(/[ \t\r\n]+/g, ' ') : normalized;
    };
    return {
      hasText: Boolean(current.trim()),
      matches: clean(current) === clean(submitted),
      hasAttachment: Boolean(scope?.querySelector(attachmentSelector))
    };
  }, {
    submitted,
    attachmentSelector: site.attachment || '[data-test-id="attachment-chip"], [data-testid="attachment-chip"], attachment-chip, uploader-file-preview, [contenteditable="false"] img',
    collapseWhitespace: Boolean(site.confirmationText)
  });
  if (draft.hasAttachment || (draft.hasText && !draft.matches) || (before.draft && !draft.hasText)) {
    throw Error('Il compositore contiene una bozza diversa dall’incarico o un allegato. La bozza è stata conservata.');
  }
  if (!draft.hasText) await input.fill(submitted, {timeout: 4000});

  const button = page.locator(site.send).filter({visible: true});
  if (await button.count() === 0) {
    try {
      await button.first().waitFor({state: 'visible', timeout: 4000});
    } catch (cause) {
      throw Error('Il pulsante di invio non è apparso. Controlla la scheda e la bozza.', {cause});
    }
  }
  if (await button.count() !== 1) throw Error('Il pulsante di invio è assente o ambiguo.');
  const ready = await readSnapshot();
  const stillStable = usingIdle && ready.visible_key === before.visible_key && (!ready.busy || permitsIdle(ready));
  const stillPending = usingPendingReminder && permitsPendingReminder(ready, true) && ready.key === before.key;
  if ((usingIdle ? !stillStable : usingPendingReminder ? !stillPending : ready.busy || ready.key !== before.key) ||
      ready.user_key !== before.user_key) {
    throw Error('Il turno è cambiato prima dell’invio.');
  }

  await button.evaluate((element, {url, selector, submitted, collapseWhitespace}) => {
    if (location.href !== url) throw Error('La conversazione scelta è cambiata.');
    const inputs = [...document.querySelectorAll(selector)].filter(node =>
      node.getClientRects().length > 0 && getComputedStyle(node).visibility === 'visible');
    const current = inputs[0]?.value ?? inputs[0]?.innerText ?? '';
    const normalize = value => {
      const text = value.replace(/\r\n?/g, '\n').replace(/\u00a0/g, ' ').trim();
      return collapseWhitespace ? text.replace(/[ \t\r\n]+/g, ' ') : text;
    };
    if (inputs.length !== 1 || normalize(current) !== normalize(submitted) ||
        element.matches(':disabled,[aria-disabled="true"]')) {
      throw Error('Il compositore o il pulsante è cambiato prima dell’invio.');
    }
    element.click();
  }, {url, selector: site.input, submitted, collapseWhitespace: Boolean(site.confirmationText)}, {timeout: 5000});

  const deadline = Date.now() + confirmationMs;
  do {
    const after = await readAfterSend();
    const sequenceAdvanced = Number.isInteger(after?.user_sequence) &&
      Number.isInteger(before.user_sequence) && after.user_sequence > before.user_sequence;
    if (after?.user_key && after.user_key !== before.user_key && (!requiresSequence || sequenceAdvanced)) {
      if (confirmationText(after.user_text) !== expected) throw Error('È comparso un turno diverso da quello inviato.');
      const confirmed = {sent: true, baseline: before.key, user_key: after.user_key, user_text: req.text};
      if (after.conversation_url) confirmed.conversation_url = after.conversation_url;
      return confirmed;
    }
    if (Date.now() < deadline) await delay(200);
  } while (Date.now() < deadline);
  throw Error('Invio non confermato nella conversazione. Controlla la chat prima di riprovare.');
}

async function serve(handle) {
  const lines = readline.createInterface({input: process.stdin, crlfDelay: Infinity});
  for await (const line of lines) {
    let reply;
    try { reply = {ok: true, result: await handle(JSON.parse(line))}; }
    catch (error) { reply = {ok: false, error: error.message}; }
    await new Promise(resolve => process.stdout.write(JSON.stringify(reply) + '\n', resolve));
  }
  // Il processo è il solo proprietario della connessione CDP, non di Chrome.
  process.exit(0);
}

module.exports = {resolveEndpoint, chosenPage, withPage, read, makeSnapshot, sendConfirmed, serve};
