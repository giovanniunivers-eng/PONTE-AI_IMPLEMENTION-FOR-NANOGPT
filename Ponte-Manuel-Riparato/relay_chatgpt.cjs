'use strict';

const {withPage, read, sendConfirmed, serve} = require('./scheda.cjs');

const selectors = {
  input: '#prompt-textarea, [data-composer-markdown][contenteditable="true"]',
  send: 'button[data-testid="send-button"], button[data-composer-send-button], button[aria-label="Invia"], button[aria-label="Send"]',
  stop: 'button[data-testid="stop-button"], button[aria-label="Stop streaming" i], button[aria-label="Interrompi generazione" i]'
};

function room(value) {
  const url = new URL(value);
  if (url.origin !== 'https://chatgpt.com' || url.username || url.password ||
      !/^\/(?:g\/g-[\w-]+\/)?c\/[a-z0-9-]+\/?$/i.test(url.pathname)) {
    throw Error('Serve una conversazione ChatGPT già aperta.');
  }
  return url.pathname.replace(/\/$/, '');
}

function selectTurn(all, text) {
  const modern = [...document.querySelectorAll('[data-virtualized-turn]')];
  if (modern.length) {
    const last = modern.at(-1);
    const keys = last.matches('[data-turn-key]') ? [last] : [...last.querySelectorAll('[data-turn-key]')];
    const users = all('[data-conversation-role="user"] + [data-chatgpt-search-unit-key], [data-content-search-unit-key]:has(> [data-conversation-role="user"]) > [data-response-body]', last);
    const replies = all('[data-content-search-unit-key]:has(> [data-conversation-role="assistant"]) > [data-response-body]', last);
    const states = [...last.querySelectorAll('[data-talvt-turn-state]')];
    if (last.hasAttribute('data-talvt-turn-state')) states.unshift(last);
    const id = keys.length === 1 ? keys[0].getAttribute('data-turn-key') : null;
    const user = id && users.length === 1 ? {id: 'modern:' + id, text: text(users[0]), sequence: modern.length} : null;
    const answer = replies.length === 1 ? replies[0] : null;
    return {user, answer: text(answer), count: modern.length,
      complete: Boolean(user && answer && states.length === 1 && states[0].getAttribute('data-talvt-turn-state') === 'complete' &&
        !answer.matches('[aria-busy="true"]')),
      busy: !user || states.some(node => node.getAttribute('data-talvt-turn-state') === 'streaming')};
  }

  const messages = all('[data-message-author-role="user"], [data-message-author-role="assistant"]');
  if (!messages.length) {
    const markers = [...document.querySelectorAll('main [data-conversation-role="user"], main [data-conversation-role="assistant"]')];
    const body = marker => {
      if (!marker) return null;
      const unit = marker.closest('[data-content-search-unit-key], [data-chatgpt-search-unit-key]');
      return unit?.querySelector('[data-response-body]') || marker.nextElementSibling;
    };
    const index = markers.findLastIndex(node => node.dataset.conversationRole === 'user');
    const query = body(markers[index]);
    const answer = index >= 0 && markers.length - index === 2 &&
      markers[index + 1].dataset.conversationRole === 'assistant' ? body(markers[index + 1]) : null;
    const user = query ? {id: 'role:' + (query.getAttribute('data-chatgpt-search-unit-key') || index), text: text(query),
      sequence: markers.filter(node => node.dataset.conversationRole === 'user').length} : null;
    return {user, answer: text(answer), count: markers.filter(node => node.dataset.conversationRole === 'assistant').length,
      complete: Boolean(answer && !answer.matches('[aria-busy="true"]')), busy: markers.length > 0 && !user};
  }

  const index = messages.findLastIndex(node => node.dataset.messageAuthorRole === 'user');
  const node = messages[index];
  const user = node ? {id: 'classic:' + (node.dataset.messageId || index), text: text(node),
    sequence: messages.filter(node => node.dataset.messageAuthorRole === 'user').length} : null;
  const answer = index >= 0 && messages.length - index === 2 ? messages[index + 1] : null;
  return {user, answer: text(answer), count: messages.filter(node => node.dataset.messageAuthorRole === 'assistant').length,
    complete: Boolean(answer && answer.dataset.messageAuthorRole === 'assistant' &&
      !answer.matches('[aria-busy="true"]') && !answer.querySelector('[aria-busy="true"]')),
    busy: !user};
}

const snapshot = (page, url = page.url()) => read(page, url, selectors, selectTurn);
const handle = req => withPage(req, room, (page, url) => {
  const capture = () => snapshot(page, url);
  return req.op === 'read' ? capture() : sendConfirmed(page, url, req, selectors, capture);
});

if (require.main === module) void serve(handle);
module.exports = {room, snapshot, handle};
