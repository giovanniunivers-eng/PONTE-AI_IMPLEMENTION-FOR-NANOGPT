'use strict';

const {withPage, read, sendConfirmed, serve} = require('./scheda.cjs');

const selectors = {
  input: '[data-test-id="prompt-input"][contenteditable="true"], rich-textarea .ql-editor[contenteditable="true"], div[role="textbox"][contenteditable="true"]',
  send: 'button.send-button, button[data-test-id="send-button"], button[aria-label="Send message" i], button[aria-label="Invia messaggio" i]',
  stop: 'button.stop-button, button[data-test-id="stop-button"], button[data-testid="stop-button"], button[aria-label="Stop" i], button[aria-label="Stop generating" i], button[aria-label="Stop response" i], button[aria-label="Stop streaming" i], button[aria-label="Interrompi" i], button[aria-label="Interrompi generazione" i], button[aria-label="Interrompi risposta" i], button[title="Stop" i], button[title="Interrompi" i]',
  confirmationText: value => String(value ?? '').replace(/[ \t\r\n\u00a0]+/g, ' ').trim(),
  requireNewSequence: true,
  allowStableIdle: true,
  allowPendingReminder: true
};

function room(value) {
  const url = new URL(value);
  if (url.origin !== 'https://gemini.google.com' || url.username || url.password ||
      !(isHome(url.pathname) || isConversation(url.pathname))) {
    throw Error('Serve la pagina iniziale ufficiale di Gemini o una conversazione Gemini.');
  }
  return url.pathname.replace(/\/$/, '') || '/';
}

const isHome = path => path === '/' || /^\/(?:u\/\d+\/)?app\/?$/.test(path);
const isConversation = path => /^\/(?:u\/\d+\/)?app\/[a-z0-9_-]+\/?$/i.test(path);

function selectTurn(all, text) {
  const promptText = node => {
    const lines = [...node.querySelectorAll('.query-text-line')];
    if (!lines.length) return text(node);
    return lines.map(line => {
      const copy = line.cloneNode(true);
      copy.querySelectorAll('br').forEach(element => element.replaceWith('\n'));
      return copy.textContent;
    }).join('\n');
  };
  const modernUser = 'section[data-test-id="user-query"]';
  const modernModel = 'section[data-test-id="model-response"]';
  const modern = all(modernUser + ', ' + modernModel);
  if (modern.length) {
    const index = modern.findLastIndex(node => node.matches(modernUser));
    const query = modern[index];
    const candidate = index >= 0 && modern.length - index === 2 ? modern[index + 1] : null;
    const model = candidate?.matches(modernModel) && candidate.parentElement === query.parentElement ? candidate : null;
    const userText = query ? all('[data-testid="user-prompt-content"]', query) : [];
    const answers = model ? all('[data-model-response-turn-id]', model) : [];
    const position = [...document.querySelectorAll(modernUser)].indexOf(query);
    const user = userText.length === 1 ? {
      id: 'modern:' + position, text: promptText(userText[0]), sequence: position + 1
    } : null;
    const answer = answers.length === 1 ? answers[0] : null;
    return {
      user, answer: text(answer), count: modern.filter(node => node.matches(modernModel)).length,
      complete: Boolean(answer && model.getAttribute('data-turn-status') === 'settled' &&
        !model.matches('[aria-busy="true"]') && !answer.matches('[aria-busy="true"]')),
      busy: !user
    };
  }

  const messages = all('user-query, model-response');
  const index = messages.findLastIndex(node => node.matches('user-query'));
  const query = messages[index];
  const userText = query ? all('.query-text', query) : [];
  const candidate = index >= 0 && messages.length - index === 2 ? messages[index + 1] : null;
  const turn = query?.closest('.conversation-container');
  const model = candidate?.matches('model-response') &&
    (!turn || candidate.closest('.conversation-container') === turn) ? candidate : null;
  const answers = model ? all('message-content', model) : [];
  const answer = answers.length === 1 ? answers[0] : null;
  const position = [...document.querySelectorAll('user-query')].indexOf(query);
  const user = userText.length === 1
    ? {id: 'classic:' + position, text: promptText(userText[0]), sequence: position + 1}
    : null;
  const actions = model && all('button[data-test-id="copy-button"], button[aria-label="Copy response" i], button[aria-label="Copia risposta" i], message-actions button', model);
  const staleMarkdown = answer && all('.markdown.markdown-main-panel[aria-live="polite"][aria-busy="true"]', answer);
  const busyNodes = turn && all('[aria-busy="true"]', turn);
  const statusBlockers = turn && all('[role="alert"], [role="progressbar"], [data-turn-status="streaming"], [data-response-status="streaming"], [data-generation-state="generating"]', turn);
  const answerText = text(answer);
  const idleCandidate = Boolean(user && model && answerText && turn && !turn.closest('[aria-busy="true"]') &&
    turn.querySelectorAll('user-query').length === 1 && turn.querySelectorAll('model-response').length === 1 &&
    staleMarkdown.length === 1 && busyNodes.length === 1 && busyNodes[0] === staleMarkdown[0] &&
    staleMarkdown[0].children.length > 0 && !statusBlockers.length);
  return {
    user, answer: answerText, count: messages.filter(node => node.matches('model-response')).length,
    complete: Boolean(answer && actions.length && !model.matches('[aria-busy="true"]') &&
      !model.querySelector('message-content[aria-busy="true"], [aria-live][aria-busy="true"]')),
    busy: messages.length > 0 && !user, idleCandidate
  };
}

const snapshot = (page, url = page.url()) => read(page, url, selectors, selectTurn);

function sendConversation(page, url, req, confirmationMs) {
  return sendConfirmed(page, url, req, selectors, () => snapshot(page, url), undefined, confirmationMs);
}

async function sendHome(page, url, req, capture = snapshot, confirmationMs = 25000) {
  if (!isHome(room(url))) throw Error('Apri la pagina iniziale di Gemini per iniziare una nuova conversazione.');
  const readHome = async () => {
    const state = await capture(page, url);
    if (state.user_key || state.count) throw Error('La pagina iniziale di Gemini contiene già una conversazione.');
    return state;
  };
  let conversationUrl;
  const readConversation = async () => {
    const current = page.url();
    if (!conversationUrl) {
      if (current === url) return null;
      if (!isConversation(room(current))) {
        throw Error('Gemini è passato a una destinazione diversa dalla nuova conversazione.');
      }
      conversationUrl = current;
    }
    const state = await capture(page, conversationUrl);
    return {...state, conversation_url: conversationUrl};
  };
  return sendConfirmed(page, url, req, selectors, readHome, undefined, confirmationMs, readConversation);
}

const handle = req => withPage(req, room, (page, url) => {
  const capture = () => snapshot(page, url);
  if (req.op === 'read') return capture();
  return isHome(room(url)) ? sendHome(page, url, req) : sendConversation(page, url, req);
});

if (require.main === module) void serve(handle);
module.exports = {room, validURL: value => (room(value), value), snapshot, handle, sendHome, sendConversation};
