// Run: node --test tests/test_remote_ui.mjs
// UI integration uses the existing Ledger Playwright installation, no download.
import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {webcrypto} from 'node:crypto';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const staticRoot = path.join(root, 'remote/app/static');
const protocol = await import('data:text/javascript;base64,' + Buffer.from(await fs.readFile(path.join(staticRoot, 'protocol.js'))).toString('base64'));
const keyBytes = webcrypto.getRandomValues(new Uint8Array(32));
const token = 'test-controller-' + webcrypto.randomUUID();
const key = await webcrypto.subtle.importKey('raw', keyBytes, 'AES-GCM', false, ['encrypt', 'decrypt']);
const basePair = {url: 'https://ledger.example', token, key: Buffer.from(keyBytes).toString('base64url')};
const codeFor = pair => Buffer.from(JSON.stringify(pair)).toString('base64url');

test('pairing requires current origin, strong key and valid token', () => {
  assert.deepEqual(protocol.parsePairCode(codeFor(basePair), basePair.url).pair, basePair);
  assert.throws(() => protocol.parsePairCode(codeFor(basePair), 'https://attacker.example'), /different/);
  assert.throws(() => protocol.parsePairCode(codeFor({...basePair, token: 'short'}), basePair.url), /token/);
  assert.throws(() => protocol.parsePairCode(codeFor({...basePair, key: 'AA'}), basePair.url), /key/);
  assert.throws(() => protocol.parsePairCode('not valid json', basePair.url), /could not be read/);
  assert.throws(() => protocol.parsePairCode('https://attacker.example/#pair=' + codeFor(basePair), basePair.url), /different/);
});

test('encrypted commands authenticate identity and hide plaintext', async () => {
  const message = {type: 'task', text: 'Private desktop request'};
  const id = webcrypto.randomUUID();
  const envelope = await protocol.seal(key, id, message);
  assert.equal(JSON.stringify(envelope).includes(message.text), false);
  assert.deepEqual(await protocol.unseal(key, id, envelope), message);
  await assert.rejects(protocol.unseal(key, webcrypto.randomUUID(), envelope));
  const corrupt = protocol.fromBase64(envelope.ciphertext); corrupt[0] ^= 1;
  await assert.rejects(protocol.unseal(key, id, {...envelope, ciphertext: protocol.toBase64(corrupt)}));
  const again = await protocol.seal(key, id, message);
  assert.notEqual(again.nonce, envelope.nonce);
});

test('real browser pairing, task flow, approvals, resume, lock and mobile layout', {timeout: 60000}, async () => {
  const events = [], commands = [], wire = [], errors = [];
  const pushEvent = async (id, message) => {
    const event_id = webcrypto.randomUUID();
    events.push({seq: events.length + 1, id, event_id, payload: await protocol.seal(key, event_id, message)});
  };
  const server = http.createServer(async (req, res) => {
    try {
      const url = new URL(req.url, 'http://localhost');
      if (url.pathname.startsWith('/api/')) {
        if (req.headers.authorization !== 'Bearer ' + token) { res.writeHead(401).end('{}'); return; }
        res.setHeader('Content-Type', 'application/json');
        if (url.pathname === '/api/status') { res.end(JSON.stringify({agent_online: true, last_seen: Date.now() / 1000, queued: 0})); return; }
        if (url.pathname === '/api/events') { res.end(JSON.stringify({events: events.filter(e => e.seq > Number(url.searchParams.get('after') || 0)), cursor: events.length})); return; }
        if (url.pathname === '/api/commands' && req.method === 'POST') {
          let raw = ''; for await (const chunk of req) raw += chunk;
          wire.push(raw); const command = JSON.parse(raw);
          commands.push({id: command.id, ...(await protocol.unseal(key, command.id, command.payload))});
          res.end(JSON.stringify({id: command.id, state: 'queued'})); return;
        }
        res.writeHead(404).end('{}'); return;
      }
      const name = url.pathname === '/' ? 'index.html' : url.pathname.slice(1);
      if (name.includes('..') || name.includes('\\')) { res.writeHead(404).end(); return; }
      const filename = path.join(staticRoot, name);
      const content = await fs.readFile(filename);
      res.setHeader('Content-Type', ({'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml'})[path.extname(filename)] || 'application/octet-stream');
      res.setHeader('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'");
      res.end(content);
    } catch (error) { res.writeHead(500).end(String(error)); }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  const pairCode = codeFor({...basePair, url: origin});
  const playwrightPath = process.env.LEDGER_PLAYWRIGHT || path.join(process.env.USERPROFILE || process.env.HOME, '.ledger/browser-runtime/node_modules/playwright/index.mjs');
  const {chromium} = await import(pathToFileURL(playwrightPath).href);
  let browser;
  const shots = path.join(process.env.USERPROFILE || process.env.HOME, 'outputs', 'ledger-remote-ui');
  await fs.mkdir(shots, {recursive: true});
  try {
    browser = await chromium.launch({headless: true, channel: 'chromium'});
    const page = await browser.newPage({viewport: {width: 1512, height: 982}});
    await page.emulateMedia({reducedMotion: 'reduce'});
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error' && !message.text().includes('favicon')) errors.push(message.text()); });
    await page.goto(origin);
    await page.getByRole('heading', {name: 'Your desktop. Within reach.'}).waitFor();
    assert.equal(await page.locator('#send-button').isDisabled(), true);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.screenshot({path: path.join(shots, 'desktop-unpaired.png')});
    await page.getByRole('button', {name: 'Connect a desktop', exact: true}).click();
    await page.getByLabel('Desktop connection code').fill(pairCode);
    await page.getByRole('button', {name: 'Connect securely'}).click();
    await page.getByText('Desktop connected', {exact: true}).waitFor();
    assert.equal(await page.evaluate(() => Boolean(sessionStorage.getItem('ledger.remote.pair.v1'))), true);
    await pushEvent(webcrypto.randomUUID(), {type: 'status', model: 'Local test model', device: 'Test desktop'});
    await page.getByLabel('Tell Ledger what you would like to do').fill('Inspect my open applications.');
    await page.getByRole('button', {name: 'Send task', exact: true}).click();
    await page.getByText('Inspect my open applications.', {exact: true}).first().waitFor();
    const task = commands.find(c => c.type === 'task'); assert.ok(task); assert.equal(task.mode, 'desktop');
    assert.equal(wire.some(raw => raw.includes('Inspect my open applications.')), false);
    await pushEvent(task.id, {type: 'task', task_id: task.id, state: 'awaiting_approval', text: task.text});
    await pushEvent(task.id, {type: 'approval', task_id: task.id, approval_id: 'test-approval', action: 'desktop.open_app', arguments: {app: 'Notepad', password: 'must-not-display'}});
    await pushEvent(task.id, {type: 'context', used: 8192, limit: 32768, checkpoints: 2});
    await pushEvent(task.id, {type: 'message', text: '<img src=x onerror=alert(1)>', model_claim: true});
    await page.getByRole('button', {name: 'Approve action'}).waitFor();
    assert.equal(await page.locator('#approvals').innerText().then(t => t.includes('must-not-display')), false);
    assert.equal(await page.locator('#messages img').count(), 0);
    assert.equal(await page.locator('#context-label').innerText(), '25%');
    await page.getByRole('button', {name: 'Approve action'}).click();
    assert.ok(commands.some(c => c.type === 'approval' && c.approval_id === 'test-approval' && c.allow === true));
    await pushEvent(task.id, {type: 'task', task_id: task.id, state: 'paused', text: task.text});
    await page.getByRole('button', {name: 'Resume', exact: true}).waitFor();
    await page.getByRole('button', {name: 'Resume', exact: true}).click();
    assert.ok(commands.some(c => c.type === 'resume' && c.task_id === task.id));
    await page.getByRole('button', {name: 'Stop task'}).click();
    assert.ok(commands.some(c => c.type === 'cancel' && c.task_id === task.id));
    await page.getByRole('button', {name: 'Refresh', exact: true}).click();
    assert.ok(commands.some(c => c.type === 'observe'));
    await page.screenshot({path: path.join(shots, 'desktop-connected-fixture.png')});
    await page.reload();
    await page.getByText('Desktop connected', {exact: true}).waitFor();
    await page.getByRole('button', {name: 'Lock this connection'}).click();
    assert.equal(await page.evaluate(() => sessionStorage.getItem('ledger.remote.pair.v1')), null);
    assert.equal(await page.locator('#messages').innerText(), '');
    assert.equal(await page.locator('#desktop-image').getAttribute('src'), null);
    await page.reload();
    await page.setViewportSize({width: 390, height: 844});
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    assert.ok(await page.locator('#sidebar').boundingBox().then(box => box.x + box.width <= 1));
    await page.screenshot({path: path.join(shots, 'mobile-unpaired.png'), fullPage: true});
    await page.getByRole('button', {name: 'Connect a desktop', exact: true}).click();
    await page.getByLabel('Desktop connection code').fill('bad-code');
    await page.getByRole('button', {name: 'Connect securely'}).click();
    await page.getByRole('alert').waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.keyboard.press('Escape');
    await page.goto(origin + '/#pair=' + pairCode);
    await page.getByText('Desktop connected', {exact: true}).waitFor();
    assert.equal(await page.evaluate(() => location.hash), '');
    assert.deepEqual(errors, []);
  } finally {
    if (browser) await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
});
