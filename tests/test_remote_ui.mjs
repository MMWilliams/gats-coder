// Run: node --test tests/test_remote_ui.mjs
// UI integration uses the existing Ledger Playwright installation, no download.
import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {webcrypto} from 'node:crypto';
import {createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import os from 'node:os';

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

test('real UI and ASGI relay exchange encrypted commands and events through SQLite', {timeout: 45000}, async () => {
  const home = process.env.USERPROFILE || process.env.HOME;
  const python = process.env.LEDGER_TEST_PYTHON || path.join(home, 'miniconda3/python.exe');
  const deps = process.env.LEDGER_TEST_PYTHONPATH || path.join(home, 'outputs/ledger-remote-test-deps');
  const temp = await fs.mkdtemp(path.join(os.tmpdir(), 'ledger-ui-relay-'));
  const portServer = http.createServer();
  await new Promise(resolve => portServer.listen(0, '127.0.0.1', resolve));
  const port = portServer.address().port;
  await new Promise(resolve => portServer.close(resolve));
  const origin = `http://127.0.0.1:${port}`;
  const agentToken = 'ui-test-agent-' + webcrypto.randomUUID();
  const env = {};
  for (const name of ['SYSTEMROOT', 'WINDIR', 'PATH', 'USERPROFILE', 'HOME', 'TEMP', 'TMP']) if (process.env[name]) env[name] = process.env[name];
  Object.assign(env, {PYTHONPATH: deps, LEDGER_REMOTE_DB: path.join(temp, 'relay.sqlite3'), LEDGER_PUBLIC_ORIGIN: origin,
    LEDGER_CONTROL_TOKEN_SHA256: createHash('sha256').update(token).digest('hex'),
    LEDGER_AGENT_TOKEN_SHA256: createHash('sha256').update(agentToken).digest('hex')});
  const child = spawn(python, ['-B', '-m', 'uvicorn', 'remote.app.main:app', '--host', '127.0.0.1', '--port', String(port), '--no-access-log'], {cwd: root, env, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe']});
  let diagnostics = '';
  child.stdout.on('data', chunk => { diagnostics += chunk.toString(); });
  child.stderr.on('data', chunk => { diagnostics += chunk.toString(); });
  let browser;
  try {
    let ready = false;
    for (let attempt = 0; attempt < 50; attempt++) {
      if (child.exitCode !== null) throw new Error('ASGI relay exited: ' + diagnostics);
      try { ready = (await fetch(origin + '/api/health')).ok; } catch {}
      if (ready) break;
      await new Promise(resolve => setTimeout(resolve, 100));
    }
    assert.equal(ready, true, diagnostics);
    const agentCall = async (route, data) => {
      const response = await fetch(origin + route, {method: data === undefined ? 'GET' : 'POST', headers: {'Authorization': 'Bearer ' + agentToken, 'Content-Type': 'application/json'}, ...(data === undefined ? {} : {body: JSON.stringify(data)})});
      assert.equal(response.status, 200, route + ': ' + await response.clone().text());
      return response.json();
    };
    await agentCall('/api/agent/heartbeat', {});
    const {chromium} = await import(pathToFileURL(process.env.LEDGER_PLAYWRIGHT || path.join(home, '.ledger/browser-runtime/node_modules/playwright/index.mjs')).href);
    browser = await chromium.launch({headless: true, channel: 'chromium'});
    const page = await browser.newPage();
    const pageErrors = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    await page.goto(origin + '/#pair=' + codeFor({...basePair, url: origin}));
    await page.getByText('Desktop connected', {exact: true}).waitFor();
    assert.equal(await page.evaluate(() => location.hash), '');
    const taskText = 'Real relay confidential task fixture: do not execute desktop input.';
    await page.getByLabel('Tell Ledger what you would like to do').fill(taskText);
    await page.getByRole('button', {name: 'Send task', exact: true}).click();
    await page.locator('#messages').getByText(taskText, {exact: true}).waitFor();
    const packet = await agentCall('/api/agent/next');
    assert.ok(packet.id);
    assert.deepEqual(await protocol.unseal(key, packet.id, packet.payload), {type: 'task', text: taskText, mode: 'desktop'});
    await agentCall('/api/agent/ack', {id: packet.id});
    const eventId = webcrypto.randomUUID();
    const payload = await protocol.seal(key, eventId, {type: 'context', task_id: packet.id, state: 'paused', reason: 'context_budget', provider: {
      assessment: {state: 'insufficient', admitted: false, telemetry: {next_prompt_estimate: 24576, context_limit: 32768,
        output_reserve: 2048, uncertainty_tokens: 1024, recovery_reserve: 2048, observation_reserve: 2048}}}});
    await agentCall('/api/events', {id: packet.id, event_id: eventId, payload});
    await page.waitForFunction(() => document.getElementById('context-label').textContent === '97% est.');
    assert.match(await page.locator('#context-reason').innerText(), /Context capacity reached/);
    assert.equal(await page.locator('#checkpoint-label').innerText(), 'Checkpoint count unavailable');
    const bytes = await fs.readFile(path.join(temp, 'relay.sqlite3'));
    assert.equal(bytes.includes(Buffer.from(taskText)), false);
    assert.deepEqual(pageErrors, []);
  } finally {
    if (browser) await browser.close();
    if (child.exitCode === null) { child.kill(); await new Promise(resolve => child.once('exit', resolve)); }
    // Keep the isolated encrypted DB in the temp artifact directory for failure diagnosis.
  }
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

test('context view maps actual browser telemetry without inventing usage or checkpoints', () => {
  const browser = protocol.contextView({type: 'context', state: 'paused', reason: 'context_budget', can_resume: true,
    provider: {assessment: {state: 'insufficient', admitted: false, telemetry: {next_prompt_estimate: 10000,
      context_limit: 32768, uncertainty_tokens: 500, output_reserve: 2048, recovery_reserve: 2048, observation_reserve: 2048}}}});
  assert.equal(browser.used, 10000); assert.equal(browser.reserved, 6644); assert.equal(browser.percent, 51);
  assert.equal(browser.checkpoints, null); assert.equal(browser.isEstimate, true); assert.equal(browser.reason, 'context_budget');
  const desktop = protocol.contextView({used: 8192, limit: 32768, checkpoints: 2, state: 'running'});
  assert.equal(desktop.percent, 25); assert.equal(desktop.checkpoints, 2);
  const unavailable = protocol.contextView({provider: null});
  assert.equal(unavailable.used, null); assert.equal(unavailable.percent, null); assert.equal(unavailable.checkpoints, null);
  const measured = protocol.contextView({provider: {provider_usage: {prompt_tokens: 4096, context_limit: 32768}}});
  assert.equal(measured.isEstimate, false); assert.equal(measured.percent, 13);
  assert.equal(protocol.contextView({used: null, limit: 32768, checkpoints: null}).percent, null);
  assert.match(protocol.pauseExplanation('uncertain_action'), /may have run/);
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
    assert.equal(await page.locator('#context-label').innerText(), '25% est.');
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
    const taskCount = await page.locator('#task-count').innerText();
    await pushEvent(webcrypto.randomUUID(), {type: 'task', command_type: 'observe', state: 'completed'});
    await pushEvent(task.id, {type: 'task', task_id: task.id, state: 'awaiting_approval'});
    await pushEvent(task.id, {type: 'approval', task_id: task.id, approval_id: 'expired-approval', action: 'desktop_click', arguments: {x: 20, y: 30}});
    await pushEvent(task.id, {type: 'task', task_id: task.id, state: 'paused', reason: 'uncertain_action', requires_review: true});
    await pushEvent(task.id, {type: 'error', task_id: task.id, text: 'Prior click outcome is unknown. Inspect the desktop before proceeding.', reason: 'uncertain_action', requires_review: true});
    await pushEvent(task.id, {type: 'context', task_id: task.id, state: 'paused', reason: 'context_budget', provider: {
      assessment: {state: 'insufficient', admitted: false, telemetry: {next_prompt_estimate: 10000, context_limit: 32768,
        uncertainty_tokens: 500, output_reserve: 2048, recovery_reserve: 2048, observation_reserve: 2048}}}});
    await page.getByRole('button', {name: 'Review & resume', exact: true}).waitFor();
    assert.equal(await page.getByRole('button', {name: 'Approve action', exact: true}).count(), 0);
    assert.equal(await page.locator('#task-count').innerText(), taskCount);
    assert.match(await page.locator('#task-notice-text').innerText(), /Prior click outcome is unknown/);
    assert.equal(await page.locator('#context-label').innerText(), '51% est.');
    assert.match(await page.locator('#context-detail').innerText(), /10,000 prompt \+ 6,644 reserved \/ 32,768/);
    assert.equal(await page.locator('#checkpoint-label').innerText(), 'Checkpoint count unavailable');
    assert.match(await page.locator('#context-reason').innerText(), /Context capacity reached/);
    const jpeg = await page.evaluate(() => { const canvas = document.createElement('canvas'); canvas.width = 4; canvas.height = 3; canvas.getContext('2d').fillRect(0, 0, 4, 3); return canvas.toDataURL('image/jpeg'); });
    await pushEvent(task.id, {type: 'screenshot', data: jpeg, width: 4, height: 3, title: 'Browser verification fixture', observation_id: 'fixture-jpeg'});
    await page.locator('#desktop-image:not([hidden])').waitFor();
    await page.waitForFunction(() => document.getElementById('desktop-image').naturalWidth === 4);
    assert.match(await page.locator('#screenshot-time').innerText(), /Snapshot received/);
    await page.getByRole('button', {name: 'Expand desktop screenshot'}).click();
    assert.equal(await page.locator('#expanded-image').getAttribute('src'), jpeg);
    await page.getByRole('button', {name: 'Close screenshot'}).click();
    await pushEvent(task.id, {type: 'screenshot', data: 'data:image/svg+xml;base64,PHN2Zy8+'});
    await pushEvent(task.id, {type: 'context', provider: null});
    await page.waitForFunction(() => document.getElementById('context-label').textContent === '—');
    assert.equal(await page.locator('#desktop-image').getAttribute('src'), jpeg);
    assert.equal(await page.locator('#context-detail').innerText(), 'Token estimate unavailable');
    await pushEvent(task.id, {type: 'task', task_id: task.id, state: 'paused', detail: 'Review still required after task state refresh.'});
    await page.waitForFunction(() => document.getElementById('task-notice-text').textContent === 'Review still required after task state refresh.');
    assert.equal(await page.getByRole('button', {name: 'Review & resume', exact: true}).isVisible(), true);
    await page.getByRole('button', {name: 'Review & resume', exact: true}).click();
    assert.equal(commands.filter(c => c.type === 'resume' && c.task_id === task.id).length, 2);
    assert.ok(await page.locator('.message-claim').count() > 0);
    await pushEvent(task.id, {type: 'task', task_id: task.id, state: 'awaiting_approval', requires_review: true});
    await pushEvent(task.id, {type: 'approval', task_id: task.id, approval_id: 'review-approval', action: 'resume_uncertain_action', arguments: {pending_action: 'desktop_click', outcome: 'unknown'}});
    await page.getByRole('button', {name: 'Approve action', exact: true}).click();
    assert.ok(commands.some(c => c.type === 'approval' && c.approval_id === 'review-approval' && c.allow === true));
    await pushEvent(task.id, {type: 'task', task_id: task.id, state: 'paused', requires_review: false});
    await page.getByRole('button', {name: 'Resume', exact: true}).waitFor();
    assert.equal(await page.getByRole('button', {name: 'Review & resume', exact: true}).count(), 0);
    assert.equal(await page.locator('#task-notice-title').innerText(), 'Your task is retained');
    assert.doesNotMatch(await page.locator('#task-notice-text').innerText(), /may have run|outcome is unknown|Review still required/);
    assert.match(await page.locator('#messages').innerText(), /Prior click outcome is unknown/);
    await pushEvent(task.id, {type: 'task', task_id: task.id, state: 'paused', detail: 'Task remains paused after review.'});
    await page.waitForFunction(() => document.getElementById('task-notice-text').textContent === 'Task remains paused after review.');
    assert.equal(await page.getByRole('button', {name: 'Resume', exact: true}).isVisible(), true);
    await pushEvent(task.id, {type: 'task', task_id: task.id, state: 'cancelled', reason: 'uncertain_action', requires_review: true});
    await page.waitForFunction(() => document.getElementById('active-task-label').textContent.startsWith('Cancelled'));
    assert.equal(await page.locator('#task-notice').isVisible(), true);
    assert.match(await page.locator('#task-notice-text').innerText(), /may have run|outcome is unknown/);
    assert.equal(await page.locator('#resume-button').isVisible(), false);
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
