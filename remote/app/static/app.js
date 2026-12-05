import {parsePairCode, importPairKey, seal, unseal, stateLabel, contextView, pauseExplanation} from './protocol.js';

const fragment = new URLSearchParams(location.hash.slice(1)).get('pair');
if (location.hash) history.replaceState(null, '', location.pathname + location.search);
const $ = id => document.getElementById(id);
const sessionKey = 'ledger.remote.pair.v1';
let pair = null, encryptionKey = null, generation = 0, cursor = 0, mode = 'desktop';
let online = false, selectedTask = null, pollTimer = null, toastTimer = null, pairing = false;
const tasks = new Map(), approvals = new Map(), received = new Set();
const timeLabel = date => date.toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'});
const validText = (value, fallback = '') => typeof value === 'string' ? value : fallback;

function toast(text, error = false) {
  $('toast').textContent = text;
  $('toast').classList.toggle('error', error);
  $('toast').hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, error ? 8500 : 4500);
}

function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.classList.add('icon'); svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', `#i-${name}`); svg.append(use); return svg;
}

function setMode(value) {
  mode = value === 'browser' ? 'browser' : 'desktop';
  document.querySelectorAll('.mode').forEach(button => {
    const active = button.dataset.mode === mode;
    button.classList.toggle('active', active); button.setAttribute('aria-pressed', String(active));
  });
  $('task-input').placeholder = mode === 'browser' ? 'What would you like Ledger to do in the browser?' : 'What would you like to do on your desktop?';
}

function updateConnection(status = {}) {
  online = Boolean(pair && status.agent_online);
  $('connection-dot').classList.toggle('online', online);
  $('top-status').classList.toggle('online', online);
  $('top-status').replaceChildren(document.createElement('span'), document.createTextNode(online ? 'Desktop connected' : pair ? 'Desktop offline' : 'Not connected'));
  $('device-state').textContent = online ? 'Secure connection active' : pair ? 'Waiting for desktop agent' : 'Not paired';
  $('lock-button').disabled = !pair;
  $('refresh-preview').disabled = !pair || !online;
  $('send-button').disabled = !pair || !$('task-input').value.trim();
  $('welcome-connect').hidden = Boolean(pair);
  $('activity-live').textContent = online ? 'CONNECTED' : 'SESSION';
}

async function api(path, options = {}, suppliedPair = pair) {
  if (!suppliedPair) throw new Error('Connect your desktop first.');
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);
  try {
    const response = await fetch(path, {...options, signal: controller.signal, cache: 'no-store', credentials: 'omit', headers: {'Authorization': `Bearer ${suppliedPair.token}`, ...(options.body ? {'Content-Type': 'application/json'} : {}), ...options.headers}});
    if (!response.ok) {
      if (response.status === 401 || response.status === 403) throw new Error('This connection was not authorized. Reconnect with a current code from your desktop.');
      if (response.status === 429) throw new Error('The relay is busy. Your task has not been discarded; try again shortly.');
      throw new Error(`The relay could not complete this request (${response.status}).`);
    }
    return await response.json();
  } catch (error) {
    if (error.name === 'AbortError') throw new Error('The relay took too long to respond. Try again when your connection returns.');
    if (error instanceof TypeError) throw new Error('Cannot reach the relay. Check your connection and try again.');
    throw error;
  } finally { clearTimeout(timeout); }
}

async function send(command, id = crypto.randomUUID()) {
  if (!pair || !encryptionKey) throw new Error('Connect your desktop first.');
  const current = generation;
  const payload = await seal(encryptionKey, id, command);
  if (current !== generation) throw new Error('The connection changed. Send your task again after pairing.');
  // A repeat uses exactly the same id and ciphertext, so an uncertain network
  // response cannot turn into duplicate desktop actions.
  const body = JSON.stringify({id, payload});
  let error;
  for (let attempt = 0; attempt < 2; attempt++) {
    try { await api('/api/commands', {method: 'POST', body}); return id; }
    catch (caught) { error = caught; if (current !== generation || /authoriz/.test(caught.message)) break; }
  }
  throw error;
}

function addActivity(text) {
  const list = $('activity-list'); list.querySelector('.activity-empty')?.remove();
  const item = document.createElement('li'); item.className = 'activity-item';
  const label = document.createElement('span'); label.textContent = text;
  const time = document.createElement('time'); time.textContent = timeLabel(new Date());
  item.append(label, time); list.prepend(item);
  while (list.children.length > 8) list.lastElementChild.remove();
}

function addMessage(text, role = 'assistant', taskId = null, claim = false) {
  if (!text) return;
  $('welcome').hidden = true;
  const row = document.createElement('article'); row.className = 'message'; row.dataset.role = role;
  if (taskId) row.dataset.taskId = taskId;
  const avatar = document.createElement('span'); avatar.className = 'message-avatar'; avatar.textContent = role === 'user' ? 'Y' : 'L'; avatar.setAttribute('aria-hidden', 'true');
  const body = document.createElement('div'); body.className = 'message-body';
  const meta = document.createElement('div'); meta.className = 'message-meta'; meta.append(document.createTextNode(({user: 'You', error: 'Ledger · attention needed', system: 'Ledger · status', tool: 'Ledger · tool output'})[role] || 'Ledger'));
  const time = document.createElement('time'); time.textContent = timeLabel(new Date()); meta.append(time);
  const content = document.createElement('p'); content.className = 'message-text'; content.textContent = text;
  body.append(meta, content);
  if (claim) { const note = document.createElement('div'); note.className = 'message-claim'; note.textContent = 'Model report · check the observed result before relying on completion.'; body.append(note); }
  row.append(avatar, body); $('messages').append(row);
  while ($('messages').children.length > 200) $('messages').firstElementChild.remove();
  $('conversation').scrollTop = $('conversation').scrollHeight;
}

function renderTasks() {
  $('task-count').textContent = String(tasks.size);
  const list = $('task-list'); list.replaceChildren();
  if (!tasks.size) { const empty = document.createElement('div'); empty.className = 'rail-empty'; empty.textContent = 'Your work will appear here. Every task keeps its place.'; list.append(empty); }
  for (const [id, task] of [...tasks].reverse()) {
    const button = document.createElement('button'); button.className = 'task-item'; button.dataset.state = task.state; button.classList.toggle('selected', id === selectedTask);
    button.setAttribute('title', `${task.text || 'Task'} · ${stateLabel(task.state)}`);
    const dot = document.createElement('span'); dot.className = 'status-dot';
    const label = document.createElement('span'); label.className = 'task-name'; label.textContent = task.text || 'Untitled task';
    button.append(dot, label); button.addEventListener('click', () => selectTask(id)); list.append(button);
  }
  const active = tasks.get(selectedTask);
  $('active-task-bar').hidden = !active;
  $('task-notice').hidden = !active || !active.requires_review && !['paused', 'failed', 'completed'].includes(active.state);
  if (active) {
    $('active-task-label').textContent = `${stateLabel(active.state)} · ${active.text || 'Your task'}`;
    $('resume-button').hidden = !['paused', 'failed'].includes(active.state);
    $('resume-button').textContent = active.requires_review ? 'Review & resume' : active.reason === 'proposed' ? 'Start' : 'Resume';
    $('cancel-button').hidden = ['completed', 'failed', 'cancelled'].includes(active.state);
    $('task-notice-title').textContent = active.requires_review ? 'Earlier action outcome is uncertain' : active.state === 'completed' ? 'Review the reported result' : active.reason === 'proposed' ? 'Ready for your review' : 'Your task is retained';
    $('task-notice-text').textContent = active.requires_review && active.state === 'cancelled'
      ? 'The task is stopped, but an earlier action may have run. Inspect the desktop to determine its outcome.'
      : active.requires_review ? (active.attention || pauseExplanation(active.reason, true))
      : active.state === 'completed' ? 'Ledger reported that it finished. Inspect the observed result before relying on completion.'
      : (active.attention || pauseExplanation(active.reason));
  }
}

function selectTask(id) {
  selectedTask = id; renderTasks();
  if (tasks.get(id)?.context) renderContext(tasks.get(id).context);
  const related = [...$('messages').children].filter(message => message.dataset.taskId === id);
  related.at(-1)?.scrollIntoView({behavior: 'smooth', block: 'nearest'});
  $('sidebar').classList.remove('mobile-open'); $('menu-button').setAttribute('aria-expanded', 'false');
}

function renderContext(view) {
  const format = value => value.toLocaleString(undefined, {maximumFractionDigits: 0});
  $('context-label').textContent = view.percent === null ? '—' : `${view.percent}%${view.isEstimate ? ' est.' : ''}`;
  $('context-progress').value = Math.min(100, Math.max(0, view.percent ?? 0));
  if (view.used !== null && view.limit !== null) {
    const detail = `${format(view.used)} prompt${view.reserved === null ? '' : ` + ${format(view.reserved)} reserved`} / ${format(view.limit)}`;
    $('context-detail').textContent = detail;
    $('context-progress').setAttribute('aria-valuetext', `${view.isEstimate ? 'Estimated budget' : 'Measured prompt'}: ${detail} tokens`);
  } else {
    $('context-detail').textContent = 'Token estimate unavailable';
    $('context-progress').removeAttribute('aria-valuetext');
  }
  $('checkpoint-label').textContent = view.checkpoints === null ? 'Checkpoint count unavailable' : `${view.checkpoints} checkpoint${view.checkpoints === 1 ? '' : 's'} saved`;
  $('context-reason').hidden = !['paused', 'insufficient', 'recovery'].includes(view.state);
  if (!$('context-reason').hidden) $('context-reason').textContent = view.state === 'recovery' ? 'Checkpoint headroom reached. Ledger is preserving the task before continuing.' : pauseExplanation(view.reason);
}

function redactArguments(value) {
  return JSON.stringify(value, (key, field) => /password|secret|credential|token/i.test(key) ? '[private]' : field, 2).slice(0, 5000);
}

function renderApprovals() {
  $('approvals').replaceChildren(); $('approval-section').hidden = !approvals.size; $('approval-count').textContent = String(approvals.size);
  for (const [id, approval] of approvals) {
    const card = document.createElement('article'); card.className = 'approval-card';
    const action = document.createElement('div'); action.className = 'approval-action'; action.textContent = validText(approval.action, 'Desktop action');
    const explanation = document.createElement('p'); explanation.textContent = 'Ledger is waiting for your decision before this action runs.';
    const args = document.createElement('pre'); args.textContent = redactArguments(approval.arguments || {});
    const buttons = document.createElement('div'); buttons.className = 'approval-buttons';
    for (const allow of [false, true]) {
      const button = document.createElement('button'); button.textContent = allow ? 'Approve action' : 'Decline'; if (allow) button.className = 'approve';
      button.addEventListener('click', async () => {
        for (const child of buttons.children) child.disabled = true;
        try {
          await send({type: 'approval', approval_id: id, allow});
          approvals.delete(id); renderApprovals(); addActivity(allow ? 'Approval sent to your desktop' : 'Action declined');
        } catch (error) { for (const child of buttons.children) child.disabled = false; toast(error.message, true); }
      }); buttons.append(button);
    }
    card.append(action, explanation, args, buttons); $('approvals').append(card);
  }
}

function handleEvent(event, commandId) {
  const taskId = validText(event.task_id, commandId);
  switch (event.type) {
    case 'status':
      $('device-name').textContent = validText(event.device, 'Your desktop');
      $('model-name').textContent = validText(event.model, 'Local intelligence');
      $('model-detail').textContent = 'Inference stays on your computer';
      break;
    case 'message': {
      const role = ['user', 'tool', 'system'].includes(event.role) ? event.role : 'assistant';
      addMessage(validText(event.text), role, taskId, event.model_claim === true || role === 'assistant' && event.model_claim !== false);
      if (event.requires_review && tasks.has(taskId)) {
        tasks.set(taskId, {...tasks.get(taskId), attention: validText(event.text), reason: validText(event.reason), requires_review: true}); renderTasks();
      }
      break;
    }
    case 'error': {
      const text = validText(event.text, 'The desktop reported an error.');
      addMessage(text, 'error', taskId); addActivity('Task needs attention');
      if (tasks.has(taskId)) {
        const previous = tasks.get(taskId);
        tasks.set(taskId, {...previous, attention: text, reason: validText(event.reason, previous.reason), requires_review: event.requires_review === true || previous.requires_review}); renderTasks();
      }
      break;
    }
    case 'screenshot': {
      if (typeof event.data !== 'string' || event.data.length > 3000000 || !/^data:image\/(jpeg|png|webp);base64,[A-Za-z0-9+/]+=*$/.test(event.data)) { addActivity('An unsupported screenshot was rejected'); break; }
      $('desktop-image').src = event.data; $('desktop-image').hidden = false; $('expanded-image').src = event.data; $('preview-empty').hidden = true;
      $('preview-state').textContent = 'SNAPSHOT'; $('preview-state').classList.add('ready'); $('expand-preview').disabled = false;
      $('preview-title').textContent = validText(event.title, 'Your desktop'); $('screenshot-time').textContent = `Snapshot received ${timeLabel(new Date())}`;
      addActivity('Desktop snapshot received'); break;
    }
    case 'task': {
      if (!taskId) break;
      if (event.command_type && event.command_type !== 'task') break;
      const previous = tasks.get(taskId) || {};
      const state = validText(event.state, previous.state || 'queued');
      const stillPaused = ['paused', 'failed'].includes(state);
      const reviewResolved = event.requires_review === false && previous.requires_review === true;
      tasks.set(taskId, {...previous, text: validText(event.text, previous.text || 'Desktop task') || previous.text || 'Desktop task', state,
        reason: validText(event.reason, stillPaused && !reviewResolved ? previous.reason : null),
        requires_review: typeof event.requires_review === 'boolean' ? event.requires_review : previous.requires_review === true,
        attention: validText(event.detail, stillPaused && !reviewResolved ? previous.attention : '')});
      if (!selectedTask || state === 'running' || state === 'awaiting_approval') selectedTask = taskId;
      if (previous.state !== state) addActivity(`${stateLabel(state)} · ${(tasks.get(taskId).text).slice(0, 55)}`);
      if (state !== 'awaiting_approval') { for (const [id, approval] of approvals) if (approval.task_id === taskId) approvals.delete(id); renderApprovals(); }
      renderTasks(); break;
    }
    case 'approval':
      if (typeof event.approval_id !== 'string') break;
      approvals.set(event.approval_id, {...event, task_id: taskId}); renderApprovals(); addActivity('An action is waiting for your approval'); break;
    case 'context': {
      const view = contextView(event);
      if (tasks.has(taskId)) {
        const previous = tasks.get(taskId);
        tasks.set(taskId, {...previous, context: view, reason: previous.requires_review ? previous.reason : view.reason || previous.reason});
        renderTasks();
      }
      if (!selectedTask || selectedTask === taskId) renderContext(view);
      break;
    }
  }
}

async function poll() {
  pollTimer = null;
  const current = generation;
  if (!pair) return;
  try {
    const [status, batch] = await Promise.all([api('/api/status'), api(`/api/events?after=${cursor}`)]);
    if (current !== generation) return;
    updateConnection(status);
    for (const event of Array.isArray(batch.events) ? batch.events : []) {
      if (current !== generation) return;
      if (!received.has(event.event_id)) {
        try {
          const message = await unseal(encryptionKey, event.event_id, event.payload);
          if (current !== generation) return;
          handleEvent(message, event.id); received.add(event.event_id);
          if (received.size > 2000) received.delete(received.values().next().value);
        } catch { addActivity('An event could not be authenticated and was not displayed'); }
      }
      if (Number.isSafeInteger(event.seq)) cursor = Math.max(cursor, event.seq);
    }
    if (Number.isSafeInteger(batch.cursor)) cursor = Math.max(cursor, batch.cursor);
  } catch (error) {
    if (current !== generation) return;
    updateConnection({agent_online: false});
    $('device-state').textContent = /authoriz/.test(error.message) ? 'Reconnect required' : 'Reconnecting to relay…';
  } finally {
    if (current === generation && pair) pollTimer = setTimeout(poll, 2500);
  }
}

async function connect(code) {
  if (pairing) return;
  pairing = true; $('pair-submit').disabled = true; $('pair-submit').textContent = 'Connecting…'; $('pair-error').hidden = true;
  try {
    const parsed = parsePairCode(code, location.origin);
    if (!crypto.subtle) throw new Error('Use Ledger over HTTPS to enable the encrypted connection.');
    const key = await importPairKey(parsed.pair);
    const status = await api('/api/status', {}, parsed.pair);
    if (pair && (pair.key !== parsed.pair.key || pair.token !== parsed.pair.token)) lock(true);
    generation++; clearTimeout(pollTimer); pair = parsed.pair; encryptionKey = key; cursor = 0; received.clear();
    try { sessionStorage.setItem(sessionKey, parsed.code); } catch { /* Memory-only pairing still works. */ }
    $('pair-code').value = ''; $('pair-dialog').close(); updateConnection(status); addActivity('Encrypted connection paired');
    $('device-name').textContent = 'Your desktop';
    poll();
  } catch (error) {
    $('pair-error').textContent = error.message; $('pair-error').hidden = false;
    if (!$('pair-dialog').open) $('pair-dialog').showModal();
  } finally { pairing = false; $('pair-submit').disabled = false; $('pair-submit').replaceChildren(document.createTextNode('Connect securely'), icon('arrow')); }
}

function lock(silent = false) {
  generation++; clearTimeout(pollTimer); pair = null; encryptionKey = null; online = false; cursor = 0; selectedTask = null; received.clear(); tasks.clear(); approvals.clear();
  try { sessionStorage.removeItem(sessionKey); } catch {}
  $('messages').replaceChildren(); $('welcome').hidden = false;
  $('desktop-image').removeAttribute('src'); $('desktop-image').hidden = true; $('expanded-image').removeAttribute('src'); $('preview-empty').hidden = false;
  $('preview-state').textContent = 'STANDBY'; $('preview-state').classList.remove('ready'); $('preview-title').textContent = 'Desktop preview'; $('expand-preview').disabled = true;
  $('screenshot-time').textContent = 'No screenshot captured'; $('model-name').textContent = 'Local intelligence'; $('model-detail').textContent = 'Your model appears when connected';
  $('device-name').textContent = 'Connect your desktop'; $('context-progress').value = 0; $('context-label').textContent = '—'; $('checkpoint-label').textContent = 'No task running';
  $('context-detail').textContent = 'Waiting for model telemetry'; $('context-reason').hidden = true; $('context-progress').removeAttribute('aria-valuetext');
  $('activity-list').replaceChildren(); $('pair-code').value = ''; $('task-input').value = '';
  if ($('image-dialog').open) $('image-dialog').close();
  renderTasks(); renderApprovals(); updateConnection();
  if (!silent) { addActivity('This browser connection is locked'); toast('Connection locked. Running desktop tasks keep their current state.'); }
}

function showPair() { $('pair-error').hidden = true; $('pair-dialog').showModal(); $('pair-code').focus(); }
$('pair-form').addEventListener('submit', event => { event.preventDefault(); connect($('pair-code').value); });
$('close-pair').addEventListener('click', () => $('pair-dialog').close());
$('welcome-connect').addEventListener('click', showPair);
$('connection-button').addEventListener('click', () => pair ? toast(online ? 'Your desktop is connected. Use the lock button to end this browser connection.' : 'Waiting for the Ledger agent on your desktop. You can queue a task while it reconnects.') : showPair());
$('lock-button').addEventListener('click', () => lock());
$('task-input').addEventListener('input', () => updateConnection({agent_online: online}));
$('task-input').addEventListener('keydown', event => { if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); $('task-form').requestSubmit(); } });
document.querySelectorAll('.mode').forEach(button => button.addEventListener('click', () => setMode(button.dataset.mode)));
document.querySelectorAll('[data-prompt]').forEach(button => button.addEventListener('click', () => { setMode(button.dataset.mode); $('task-input').value = button.dataset.prompt; $('task-input').focus(); updateConnection({agent_online: online}); }));
$('task-form').addEventListener('submit', async event => {
  event.preventDefault(); const text = $('task-input').value.trim(); if (!text) return;
  if (!pair) { showPair(); return; }
  $('send-button').disabled = true;
  const id = crypto.randomUUID();
  try {
    await send({type: 'task', text, mode}, id);
    tasks.set(id, {text, state: 'queued'}); selectedTask = id; renderTasks(); addMessage(text, 'user', id); addActivity(online ? 'Task sent to your desktop' : 'Task queued for your desktop');
    $('task-input').value = '';
  } catch (error) { toast(error.message, true); }
  updateConnection({agent_online: online});
});
$('refresh-preview').addEventListener('click', async () => {
  $('refresh-preview').disabled = true;
  try { await send({type: 'observe'}); toast('Snapshot requested from your desktop.'); }
  catch (error) { toast(error.message, true); }
  $('refresh-preview').disabled = !pair || !online;
});
for (const type of ['resume', 'cancel']) $(type + '-button').addEventListener('click', async () => {
  if (!selectedTask) return;
  const button = $(type + '-button'); button.disabled = true;
  try { await send({type, task_id: selectedTask}); addActivity(type === 'resume' ? 'Resume requested' : 'Stop requested'); }
  catch (error) { toast(error.message, true); }
  finally { button.disabled = false; }
});
$('new-task').addEventListener('click', () => { selectedTask = null; renderTasks(); $('task-input').value = ''; $('task-input').focus(); updateConnection({agent_online: online}); $('sidebar').classList.remove('mobile-open'); $('menu-button').setAttribute('aria-expanded', 'false'); });
$('workspace-button').addEventListener('click', () => { $('task-input').focus(); $('sidebar').classList.remove('mobile-open'); $('menu-button').setAttribute('aria-expanded', 'false'); });
$('menu-button').addEventListener('click', () => { const open = $('sidebar').classList.toggle('mobile-open'); $('menu-button').setAttribute('aria-expanded', String(open)); });
$('expand-preview').addEventListener('click', () => $('image-dialog').showModal());
$('close-image').addEventListener('click', () => $('image-dialog').close());
document.addEventListener('keydown', event => { if (event.key === 'Escape') { $('sidebar').classList.remove('mobile-open'); $('menu-button').setAttribute('aria-expanded', 'false'); } });
document.addEventListener('click', event => { if (innerWidth <= 980 && !$('sidebar').contains(event.target) && !$('menu-button').contains(event.target)) { $('sidebar').classList.remove('mobile-open'); $('menu-button').setAttribute('aria-expanded', 'false'); } });
document.addEventListener('visibilitychange', () => { if (!document.hidden && pair && pollTimer) { clearTimeout(pollTimer); pollTimer = null; poll(); } });
window.addEventListener('hashchange', () => {
  const code = new URLSearchParams(location.hash.slice(1)).get('pair');
  if (location.hash) history.replaceState(null, '', location.pathname + location.search);
  if (code) connect(code);
});

updateConnection();
let stored = null;
try { stored = sessionStorage.getItem(sessionKey); } catch {}
if (fragment || stored) connect(fragment || stored);
