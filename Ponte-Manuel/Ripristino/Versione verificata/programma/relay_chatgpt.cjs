'use strict';
const {chromium} = require('./browser/node_modules/playwright-core');
const {createHash} = require('node:crypto');
const {readFileSync} = require('node:fs');

function room(value) {
  const url = new URL(value);
  if (url.origin !== 'https://chatgpt.com' || url.username || url.password ||
      !/^\/(?:g\/g-[\w-]+\/)?c\/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\/?$/i.test(url.pathname))
    throw Error('Serve la conversazione ChatGPT scelta da Manuel');
  return url.pathname.replace(/\/$/, '');
}
const hash = text => createHash('sha256').update(text).digest('hex');
const normalize = text => text.trim().replace(/\s+/g, ' ');
async function snapshot(page) {
  const messages = await page.evaluate(() => {
    const old = [...document.querySelectorAll('[data-message-author-role]')];
    if (old.length) return old.map(node => ({role:node.dataset.messageAuthorRole, id:node.dataset.messageId, text:(node.innerText || '').trim()}));
    return [...document.querySelectorAll('main [data-conversation-role]')].map(heading => {
      const unit = heading.closest('[data-chatgpt-search-unit-key]') ||
                   heading.parentElement.querySelector('[data-chatgpt-search-unit-key]');
      const content = unit || heading.nextElementSibling;
      if (!content) return null;
      const copy = content.cloneNode(true);
      copy.querySelectorAll('[data-conversation-role],button,svg,.sr-only').forEach(node=>node.remove());
      copy.querySelectorAll('br').forEach(node=>node.replaceWith('\n'));
      copy.querySelectorAll('p').forEach(node=>node.append('\n'));
      return {role:heading.dataset.conversationRole, id:unit?.dataset.chatgptSearchUnitKey,
              text:(copy.textContent || '').trim()};
    }).filter(Boolean);
  });
  let user = {}, model = {}, paired = null, count = 0;
  for (const [i, msg] of messages.entries()) {
    const turn = {key: msg.id || hash(i + '\n' + msg.text), text: msg.text};
    if (msg.role === 'user') user = turn;
    if (msg.role === 'assistant') { model = turn; paired = user.key; count++; }
  }
  const busy = await page.locator('[data-testid="stop-button"],button[aria-label*="Stop streaming"],button[aria-label*="Interrompi"],[data-talvt-turn-state="streaming"]').first().isVisible();
  return {user_key:user.key, user_text:user.text || '', response_user_key:paired,
          key:model.key || 'empty', text:model.text || '', count, busy,
          user_is_bridge:/^PONTE_/.test(user.text || '')};
}
async function handle(req) {
  const wanted = room(req.url);
  const browser = await chromium.connectOverCDP('http://127.0.0.1:9222', {timeout:10000});
  try {
    const matches = browser.contexts().flatMap(context => context.pages()).filter(page => {
      try {return room(page.url()) === wanted;} catch {return false;}
    });
    const page = await require('./scheda.cjs').chosenPage(matches,req.scheda);
    const before = await snapshot(page);
    if (req.op === 'read') return before;
    if (req.op !== 'send' || !before.count || before.busy || before.key !== req.baseline) throw Error('Turno ChatGPT cambiato o occupato');
    if (normalize(before.user_text) === normalize(req.text)) return {sent:true,duplicate:true,baseline:before.key};
    const box = page.locator('#prompt-textarea,[data-composer-markdown][contenteditable=true]').first();
    if (!await box.isVisible() || (await box.innerText()).trim()) throw Error('Controllare accesso e bozza ChatGPT');
    if (room(page.url()) !== wanted) throw Error('Conversazione cambiata');
    await box.fill(req.text, {timeout:4000});
    if (room(page.url()) !== wanted) throw Error('Conversazione cambiata');
    await page.locator('[data-testid="send-button"],button[aria-label="Invia"],button[aria-label="Send"]').last().click({timeout:5000});
    const deadline = Date.now()+10000;
    do {
      const after = await snapshot(page);
      if (normalize(after.user_text) === normalize(req.text) && after.user_key !== before.user_key)
        return {sent:true,baseline:before.key};
      await new Promise(resolve => setTimeout(resolve,200));
    } while (Date.now() < deadline);
    throw Error('Consegna ChatGPT da verificare nella conversazione');
  } finally {await browser.close();}
}
if (require.main === module) {
  const req = JSON.parse(readFileSync(0,'utf8').trim());
  handle(req).then(result => console.log(JSON.stringify({ok:true,result})),
                   error => console.log(JSON.stringify({ok:false,error:error.message})));
}
module.exports = {room,snapshot};
