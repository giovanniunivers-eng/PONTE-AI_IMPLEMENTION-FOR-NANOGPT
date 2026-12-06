'use strict';

const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {join} = require('node:path');
const {test} = require('node:test');
const {chromium} = require('./browser/node_modules/playwright-core');
const {snapshot, sendConversation} = require('./relay_gemini.cjs');

const url = 'https://gemini.google.com/app/point-test-offline';
async function closeTestBrowser(browser) {
  const closing = browser.close().then(() => true, () => true);
  await Promise.race([closing, new Promise(resolve => setTimeout(() => resolve(false), 1500))]);

  // Stop only the disposable headless Chrome profile used by this relay test.
  let pids = [];
  try {
    const query = `Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'chrome.exe' -and ($_.ParentProcessId -eq ${process.pid} -or $_.CommandLine -match '--user-data-dir=.*playwright_chromiumdev_profile') } | Select-Object -ExpandProperty ProcessId`;
    pids = execFileSync('powershell.exe', ['-NoProfile', '-Command', query], {encoding: 'utf8', timeout: 5000})
      .split(/\s+/).filter(pid => /^\d+$/.test(pid));
  } catch {}
  for (const pid of pids) {
    try { execFileSync('taskkill.exe', ['/PID', pid, '/T', '/F'], {stdio: 'ignore', timeout: 5000}); } catch {}
  }
  await Promise.race([closing, new Promise(resolve => setTimeout(resolve, 1000))]);
}

const fixture = `
  <form><rich-textarea><div class="ql-editor" contenteditable="true"></div></rich-textarea>
    <button type="button" class="send-button" onclick="submitPrompt()">Invia</button></form>
  <script>
  window.clicks = 0;
  function addTurn(lines, busy) {
    const turn = document.createElement('div');
    turn.className = 'conversation-container';
    turn.innerHTML = '<user-query><div class="query-text"><h5>Hai detto: etichetta del lettore di schermo</h5></div></user-query>' +
      '<model-response><message-content><div class="markdown markdown-main-panel" aria-live="polite"><p>Testo della risposta locale</p></div></message-content></model-response>';
    for (const text of lines) {
      const line = document.createElement('p');
      line.className = 'query-text-line';
      line.textContent = text;
      turn.querySelector('.query-text').append(line);
    }
    if (busy) {
      turn.querySelector('.markdown').setAttribute('aria-busy', 'true');
    } else {
      turn.querySelector('model-response').insertAdjacentHTML('beforeend', '<button data-test-id="copy-button">Copia</button>');
    }
    document.querySelector('form').before(turn);
  }
  function addPendingTurn(line) {
    const turn = document.createElement('div');
    turn.className = 'conversation-container';
    turn.innerHTML = '<user-query><div class="query-text"><h5>Hai detto: etichetta del lettore di schermo</h5></div></user-query>';
    const text = document.createElement('p');
    text.className = 'query-text-line';
    text.textContent = line;
    turn.querySelector('.query-text').append(text);
    document.querySelector('form').before(turn);
  }
  addTurn(['Turno precedente'], false);
  addTurn(['Ultimo turno prima dell’invio'], false);
  function submitPrompt() {
    window.clicks++;
    const current = [...document.querySelectorAll('.conversation-container')].at(-1);
    current.hidden = true;
    setTimeout(() => {
      current.hidden = false;
      const lines = window.simulateForeignTurn ? ['Riga uno', 'Riga due senza punto'] :
        (window.nextTurnLines ?? ['Riga uno', 'Riga due.']);
      window.nextTurnLines = undefined;
      addTurn(lines, true);
      document.querySelector('.ql-editor').textContent = '';
    }, 550);
  }
  </script>`;

test('Gemini ignora i metadati UI e i vecchi turni, ma rifiuta un nuovo testo diverso', async () => {
  const executablePath = process.env.PONTEAI_CHROME ??
    join(process.env.ProgramFiles, 'Google', 'Chrome', 'Application', 'chrome.exe');
  const browser = await chromium.launch({headless: true, executablePath});
  try {
    const page = await browser.newPage({serviceWorkers: 'block'});
    await page.route('**/*', route => route.request().url() === url
      ? route.fulfill({contentType: 'text/html; charset=utf-8', body: fixture})
      : route.abort());
    await page.goto(url, {waitUntil: 'domcontentloaded'});
    const before = await snapshot(page);
    assert.equal(before.user_text, 'Ultimo turno prima dell’invio');
    assert.equal(before.busy, false);
    const req = {text: 'Riga  uno\n\nRiga due.', baseline: before.key, previous_user: before.user_key};

    const confirmed = await sendConversation(page, url, req, 5000);
    assert.equal(confirmed.user_text, req.text);
    const after = await snapshot(page);
    assert.equal(after.user_text, 'Riga uno\nRiga due.');
    assert.equal(after.user_key, confirmed.user_key);
    assert.equal(after.busy, true);
    assert.equal(after.text, '');
    assert.equal(after.response_user_key, null);
    assert.equal(after.visible_text, 'Testo della risposta locale');
    assert.equal(after.visible_response_user_key, confirmed.user_key);
    assert.equal(after.idle_candidate, true);
    assert.equal(await page.evaluate(() => window.clicks), 1);

    const sameTurn = {text: req.text, baseline: after.key, previous_user: after.user_key};
    await assert.rejects(sendConversation(page, url, sameTurn, 5000), /ancora rispondendo/);
    await assert.rejects(sendConversation(page, url, {...sameTurn, allow_settled_key: 'wrong'}, 5000), /ancora rispondendo/);
    await page.evaluate(() => {
      document.querySelector('form').insertAdjacentHTML('beforeend', '<button aria-label="Stop">Stop</button>');
    });
    assert.equal((await snapshot(page)).idle_candidate, false);
    const allowed = {...sameTurn, allow_settled_key: after.visible_key};
    await assert.rejects(sendConversation(page, url, allowed, 5000), /ancora rispondendo/);
    assert.equal(await page.evaluate(() => window.clicks), 1);
    await page.evaluate(() => document.querySelector('button[aria-label="Stop"]').remove());
    assert.equal((await sendConversation(page, url, allowed, 5000)).sent, true);
    assert.equal(await page.evaluate(() => window.clicks), 2);

    await page.reload({waitUntil: 'domcontentloaded'});
    await page.evaluate(() => { window.simulateForeignTurn = true; });
    await assert.rejects(sendConversation(page, url, req, 5000), /turno diverso/);
    assert.equal(await page.evaluate(() => window.clicks), 1);
  } finally {
    await closeTestBrowser(browser);
  }
});

test('Gemini riprende soltanto la bozza identica all’incarico', async () => {
  const executablePath = process.env.PONTEAI_CHROME ??
    join(process.env.ProgramFiles, 'Google', 'Chrome', 'Application', 'chrome.exe');
  const browser = await chromium.launch({headless: true, executablePath});
  try {
    const page = await browser.newPage({serviceWorkers: 'block'});
    await page.route('**/*', route => route.request().url() === url
      ? route.fulfill({contentType: 'text/html; charset=utf-8', body: fixture})
      : route.abort());
    await page.goto(url, {waitUntil: 'domcontentloaded'});
    const before = await snapshot(page);
    const req = {text: 'Riga  uno\n\nRiga due.', baseline: before.key, previous_user: before.user_key};

    await page.locator('.ql-editor').fill(req.text);
    assert.equal((await snapshot(page)).draft, true);
    const sent = await sendConversation(page, url, req, 5000);
    assert.equal(sent.user_text, req.text);
    assert.equal(await page.evaluate(() => window.clicks), 1);

    await page.reload({waitUntil: 'domcontentloaded'});
    const clean = await snapshot(page);
    const mismatch = {text: 'Incarico diverso', baseline: clean.key, previous_user: clean.user_key};
    await page.locator('.ql-editor').fill('Bozza da conservare');
    await assert.rejects(sendConversation(page, url, mismatch, 5000), /bozza diversa/);
    assert.equal(await page.locator('.ql-editor').innerText(), 'Bozza da conservare');
    assert.equal(await page.evaluate(() => window.clicks), 0);
  } finally {
    await closeTestBrowser(browser);
  }
});

test('Il richiamo è inviabile solo se il turno è pendente e Gemini non sta generando', async () => {
  const executablePath = process.env.PONTEAI_CHROME ??
    join(process.env.ProgramFiles, 'Google', 'Chrome', 'Application', 'chrome.exe');
  const browser = await chromium.launch({headless: true, executablePath});
  try {
    const page = await browser.newPage({serviceWorkers: 'block'});
    await page.route('**/*', route => route.request().url() === url
      ? route.fulfill({contentType: 'text/html; charset=utf-8', body: fixture})
      : route.abort());
    await page.goto(url, {waitUntil: 'domcontentloaded'});
    await page.evaluate(() => {
      const turn = document.createElement('div');
      turn.className = 'conversation-container';
      turn.innerHTML = '<user-query><div class="query-text"><h5>Hai detto: etichetta del lettore di schermo</h5></div></user-query>';
      const line = document.createElement('p');
      line.className = 'query-text-line';
      line.textContent = 'Incarico ancora in attesa';
      turn.querySelector('.query-text').append(line);
      document.querySelector('form').before(turn);
    });
    const pending = await snapshot(page);
    assert.equal(pending.busy, true);
    assert.equal(pending.generating, false);
    const reminder = {
      text: 'Continua l’incarico', baseline: pending.key, previous_user: pending.user_key,
      allow_pending_reminder: true
    };
    await page.evaluate(() => {
      document.querySelector('form').insertAdjacentHTML('beforeend', '<button aria-label="Stop">Stop</button>');
    });
    assert.equal((await snapshot(page)).generating, true);
    await assert.rejects(sendConversation(page, url, reminder, 5000), /ancora rispondendo/);
    assert.equal(await page.evaluate(() => window.clicks), 0);
    await page.evaluate(() => document.querySelector('button[aria-label="Stop"]').remove());
    const idle = await snapshot(page);
    await page.evaluate(() => { window.nextTurnLines = ['Continua l’incarico']; });
    const sent = await sendConversation(page, url, {...reminder, baseline: idle.key, previous_user: idle.user_key}, 5000);
    assert.equal(sent.user_text, reminder.text);
    assert.equal(await page.evaluate(() => window.clicks), 1);
  } finally {
    await closeTestBrowser(browser);
  }
});
