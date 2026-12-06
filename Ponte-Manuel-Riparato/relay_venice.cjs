'use strict';

// Venice è il modello nella stanza OpenRouter già scelta.
const {withPage, read, sendConfirmed, serve} = require('./scheda.cjs');

const selectors = {
  input: 'textarea[placeholder^="Ask anything" i], textarea[placeholder^="Chiedi" i], textarea[data-testid="chat-input"]',
  send: 'button[aria-label="Send message" i], button[aria-label="Invia messaggio" i], button[data-testid="send-button"]:not([aria-label^="Stop" i]):not([aria-label^="Interrompi" i])',
  stop: 'button[data-testid="stop-button"], button[aria-label="Stop" i], button[aria-label="Stop generating" i], button[aria-label="Interrompi" i], button[aria-label="Interrompi generazione" i]'
};

function roomId(value) {
  const url = new URL(value);
  const rooms = url.searchParams.getAll('room');
  if (url.origin !== 'https://openrouter.ai' || url.username || url.password ||
      !/^\/chat\/?$/.test(url.pathname) || rooms.length !== 1 || !/^orc-[a-z0-9-]+$/i.test(rooms[0])) {
    throw Error('Serve una stanza OpenRouter già aperta.');
  }
  return rooms[0];
}

function selectTurn(all) {
  const messages = all('[data-message-bubble="user"], [data-message-bubble="assistant"]');
  const index = messages.findLastIndex(node => node.dataset.messageBubble === 'user');
  const query = messages[index];
  const clean = (node, literal = false) => {
    if (!node) return '';
    const blocks = node.querySelectorAll('pre > code');
    if (literal && blocks.length === 1) return (blocks[0].textContent || '').trim();
    const copy = node.cloneNode(true);
    copy.querySelectorAll('[data-message-chrome], button, svg, .sr-only').forEach(element => element.remove());
    copy.querySelectorAll('br').forEach(element => element.replaceWith('\n'));
    copy.querySelectorAll('p').forEach(element => element.append('\n'));
    return (copy.textContent || '').trim();
  };
  const user = query ? {id: 'openrouter:' + (query.getAttribute('data-message-id') || index), text: clean(query, true),
    sequence: messages.filter(node => node.dataset.messageBubble === 'user').length} : null;
  const model = index >= 0 && messages.length - index === 2 ? messages[index + 1] : null;
  const body = clean(model);
  const incomplete = (body.startsWith('<response') && !body.endsWith('</response>')) ||
    (body.startsWith('[[PONTE_AVVIO]]') && !body.endsWith('[[/PONTE_AVVIO]]')) ||
    (body.startsWith('[[PONTE]]') && !body.endsWith('[[/PONTE]]'));
  const answer = body.match(/^<response>\s*([\s\S]*?)\s*<\/response>$/i)?.[1] ?? body;
  return {
    user, answer, count: messages.filter(node => node.dataset.messageBubble === 'assistant').length,
    complete: Boolean(model && model.dataset.messageBubble === 'assistant' && !incomplete &&
      !model.matches('[aria-busy="true"], [data-streaming="true"]') &&
      !model.querySelector('[aria-busy="true"], [data-streaming="true"]'))
  };
}

function wireText(text) {
  const count = (text.match(/`+/g) ?? []).reduce((longest, run) => Math.max(longest, run.length + 1), 3);
  const fence = '`'.repeat(count);
  return fence + 'text\n' + text + '\n' + fence;
}

const snapshot = (page, url = page.url()) => read(page, url, selectors, selectTurn);
const handle = req => withPage(req, roomId, (page, url) => {
  const capture = () => snapshot(page, url);
  return req.op === 'read' ? capture() : sendConfirmed(page, url, req, selectors, capture, wireText);
});

if (require.main === module) void serve(handle);
module.exports = {roomId, snapshot, handle, wireText};
