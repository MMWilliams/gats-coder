/* Local-only, buildless browser practice portal. All records come from the API.
 * Presentation randomness never changes task data or supplies task answers. */
(() => {
  'use strict';
  const app = document.getElementById('app');
  let viewportFrame = 0;
  let viewportBaseline = Math.max(innerHeight, document.documentElement.clientHeight);
  let viewportLayoutWidth = innerWidth;
  let dockedComposer = null;
  function editableField(node) {
    return node instanceof Element && !node.matches(':disabled') && node.matches(
      'textarea,input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=button]):not([type=submit]):not([type=file]),select,[contenteditable=true]');
  }
  function releaseComposer() {
    if (!dockedComposer) return;
    dockedComposer.classList.remove('keyboard-composer');
    const conversation = dockedComposer.closest('.conversation');
    conversation?.classList.remove('has-keyboard-composer');
    conversation?.style.removeProperty('--composer-space');
    dockedComposer = null;
  }
  function syncViewport() {
    viewportFrame = 0;
    const root = document.documentElement;
    const viewport = window.visualViewport;
    const height = Math.max(1, viewport?.height || innerHeight);
    const width = Math.min(innerWidth, Math.max(1, viewport?.width || innerWidth));
    const top = Math.max(0, viewport?.offsetTop || 0);
    const left = Math.max(0, viewport?.offsetLeft || 0);
    root.style.setProperty('--visible-height', `${height}px`);
    root.style.setProperty('--visible-width', `${width}px`);
    root.style.setProperty('--visible-top', `${top}px`);
    root.style.setProperty('--visible-left', `${left}px`);
    root.style.setProperty('--keyboard-inset', `${Math.max(0, innerHeight - top - height)}px`);
    const focused = document.activeElement;
    const editing = editableField(focused);
    if (!editing || Math.abs(innerWidth - viewportLayoutWidth) > 60) {
      viewportBaseline = Math.max(innerHeight, root.clientHeight);
      viewportLayoutWidth = innerWidth;
    }
    const composer = editing ? focused.closest('.message-composer') : null;
    // A focused phone composer also stays docked with a hardware keyboard.
    const phoneComposer = composer && matchMedia('(max-width: 1024px)').matches;
    const keyboard = editing && (viewportBaseline - height > 100 || phoneComposer)
      && Math.abs((viewport?.scale || 1) - 1) < .05;
    root.classList.toggle('keyboard-visible', Boolean(keyboard));
    if (dockedComposer && (dockedComposer !== composer || !keyboard || !dockedComposer.isConnected)) releaseComposer();
    if (keyboard && composer && dockedComposer !== composer) {
      const conversation = composer.closest('.conversation');
      conversation?.style.setProperty('--composer-space', `${composer.getBoundingClientRect().height}px`);
      conversation?.classList.add('has-keyboard-composer');
      composer.classList.add('keyboard-composer');
      dockedComposer = composer;
    }
    if (editing && !composer && keyboard) {
      requestAnimationFrame(() => {
        if (document.activeElement !== focused || !focused.isConnected) return;
        const bounds = focused.getBoundingClientRect();
        const padding = Math.max(12, parseFloat(getComputedStyle(document.body).paddingTop) || 0);
        const delta = bounds.bottom > top + height - padding ? bounds.bottom - (top + height - padding)
          : bounds.top < top + padding ? bounds.top - (top + padding) : 0;
        if (Math.abs(delta) > 1) {
          focused.scrollIntoView({block: 'nearest', inline: 'nearest', behavior: 'auto'});
          const current = focused.getBoundingClientRect();
          const adjustment = current.bottom > top + height - padding ? current.bottom - (top + height - padding)
            : current.top < top + padding ? current.top - (top + padding) : 0;
          if (Math.abs(adjustment) > 1) window.scrollBy({top: adjustment, left: 0, behavior: 'auto'});
        }
      });
    }
  }
  function queueViewport() {
    if (!viewportFrame) viewportFrame = requestAnimationFrame(syncViewport);
  }
  function labelResponsiveTables() {
    app.querySelectorAll('table').forEach(table => {
      const headings = [...table.querySelectorAll('thead th')].map(cell => cell.textContent.trim());
      table.querySelectorAll('tbody tr').forEach(row => [...row.cells].forEach((cell, index) => {
        if (headings[index] && cell.colSpan === 1) cell.dataset.label = headings[index];
      }));
    });
  }
  window.visualViewport?.addEventListener('resize', queueViewport);
  window.visualViewport?.addEventListener('scroll', queueViewport);
  window.addEventListener('resize', queueViewport);
  window.addEventListener('orientationchange', queueViewport);
  document.addEventListener('focusin', queueViewport);
  document.addEventListener('focusout', queueViewport);
  const separatePage = ['/directory', '/chat'].includes(location.pathname);
  const operator = !location.pathname.startsWith('/arena') && !separatePage;
  const greetingPage = location.pathname === '/chat' ? 'chat' : 'directory';
  const suppliedSeed = new URLSearchParams(location.search).get('seed');
  const seed = suppliedSeed !== null && /^\d+$/.test(suppliedSeed)
    ? Number(suppliedSeed) >>> 0 : crypto.getRandomValues(new Uint32Array(1))[0];
  function randomSource(value) {
    return () => {
      let t = value += 0x6D2B79F5;
      t = Math.imul(t ^ t >>> 15, t | 1);
      t ^= t + Math.imul(t ^ t >>> 7, t | 61);
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }
  function hash(value) {
    let h = seed ^ 2166136261;
    for (const c of value) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
    return h >>> 0;
  }
  const rng = randomSource(seed);
  const variant = {
    layout: ['sidebar', 'topbar', 'split'][Math.floor(rng() * 3)],
    theme: ['teal', 'indigo', 'moss'][Math.floor(rng() * 3)],
    density: rng() > .5 ? 'comfortable' : 'compact',
    cards: rng() > .5,
    steps: rng() > .42,
    reversed: rng() > .5,
    words: Math.floor(rng() * 3),
  };
  const icons = {
    grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    chat: '<path d="M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.7A8.4 8.4 0 0 1 4 11.5a8.5 8.5 0 0 1 4.7-7.6 8.4 8.4 0 0 1 3.8-.9h.5a8.5 8.5 0 0 1 8 8z"/>',
    form: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h6"/>',
    box: '<path d="m21 8-9 5-9-5m9 5v9M3 7l9-5 9 5v10l-9 5-9-5zM7.5 4.5l9 5"/>',
    calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 11h18M8 15h2m4 0h2m-8 3h2"/>',
    users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2m20 0v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/><circle cx="9" cy="7" r="4"/>',
    arrow: '<path d="M5 12h14m-6-6 6 6-6 6"/>',
    refresh: '<path d="M20 7v5h-5M4 17v-5h5"/><path d="M6.1 6.1A8 8 0 0 1 19.3 9M4.7 15a8 8 0 0 0 13.2 2.9"/>',
    check: '<path d="m5 12 4 4L19 6"/>',
    play: '<path d="m8 4 12 8-12 8z"/>',
    stop: '<rect x="5" y="5" width="14" height="14" rx="2"/>',
    lock: '<rect x="4" y="10" width="16" height="12" rx="2"/><path d="M8 10V6a4 4 0 0 1 8 0v4m-4 6v2"/>',
    search: '<circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/>',
    close: '<path d="m6 6 12 12M18 6 6 18"/>',
    pulse: '<path d="M2 12h5l3-8 4 16 3-8h5"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a20 20 0 0 1 0 18 20 20 0 0 1 0-18"/>',
    logout: '<path d="M9 5H5v14h4m5-14 7 7-7 7M8 12h13"/>',
  };
  const ico = (name) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name] || icons.grid}</svg>`;
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const idFor = (key) => `f-${hash(key).toString(36)}`;
  const shuffle = (items, key) => {
    const out = [...items], rand = randomSource(hash(key));
    for (let i = out.length - 1; i > 0; i--) {const j = Math.floor(rand() * (i + 1)); [out[i], out[j]] = [out[j], out[i]];}
    return out;
  };
  const pretty = (value) => String(value ?? '').replace(/[_-]/g, ' ').replace(/^./, (c) => c.toUpperCase());
  const money = (value) => new Intl.NumberFormat('en-US', {style:'currency',currency:'USD'}).format(Number(value) || 0);
  const time = (value) => {if (!value) return 'Just now'; const d = new Date(value); return Number.isNaN(+d) ? value : d.toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'});};
  const initials = (name) => String(name || 'L').split(/\s+/).map(n => n[0]).slice(0, 2).join('').toUpperCase();
  const navNames = {
    chat: ['Inbox', 'Conversations', 'Messages'], requests: ['Requests', 'Order desk', 'Submissions'],
    catalog: ['Catalog', 'Inventory', 'Products'], appointments: ['Schedule', 'Appointments', 'Calendar'],
    contacts: ['Directory', 'Contacts', 'People'],
  };
  const views = ['chat', 'requests', 'catalog', 'appointments', 'contacts'];
  const ui = {
    view: 'chat', thread: '', requestStep: 0, request: {}, appointment: {}, messages: {},
    search: '', category: '', sort: 'name', page: 1, requestSearch: '', requestStatus: '',
    contactSearch: '', requestNotice: '', appointmentNotice: '', login: {}, training: {rounds:0, model:'qwen3.5-9b-uncensored:latest'},
    greetingDifficulty: null,
  };
  const greeting = {directory:null, email:'', results:[], searched:false, selected:null,
    restoreId:'', sequence:0, historyLoading:null, pending:new Set(), revisions:new Map(), notices:new Map()};
  const isGreeting = () => state?.round?.kind === 'directory_greetings';
  let state = null, metrics = {}, events = [], grade = null, loading = false;
  const storageKey = () => `ledger-lab-drafts:${state?.round?.id || 'none'}`;
  function saveDrafts() {
    try { sessionStorage.setItem(storageKey(), JSON.stringify({request:ui.request, appointment:ui.appointment, messages:ui.messages, thread:ui.thread, view:ui.view,
      ...(isGreeting() ? {greeting:{email:greeting.email, selectedId:greeting.selected?.id || ''}} : {})})); } catch (_) { /* Storage may be disabled. */ }
  }
  function loadDrafts() {
    try {
      const saved = JSON.parse(sessionStorage.getItem(storageKey()) || 'null');
      if (saved) for (const key of ['request','appointment','messages','thread','view']) if (saved[key]) ui[key] = saved[key];
      if (isGreeting() && saved?.greeting) {
        greeting.email = saved.greeting.email || ''; greeting.restoreId = saved.greeting.selectedId || '';
      }
    } catch (_) { /* A malformed local draft must not block the portal. */ }
    if (!views.includes(ui.view)) ui.view = 'chat';
  }
  async function api(path, body) {
    const response = await fetch(`/api/${path}`, {
      method: body === undefined ? 'GET' : 'POST', cache:'no-store',
      headers: body === undefined ? {} : {'Content-Type':'application/json'},
      ...(body === undefined ? {} : {body:JSON.stringify(body)}),
    });
    let result;
    try { result = await response.json(); } catch (_) { throw new Error(`The local server returned an unreadable response (${response.status}).`); }
    if (!response.ok) throw new Error(result.error || `Request failed (${response.status}).`);
    return result;
  }
  function notify(message, error = false) {
    const container = document.getElementById('notifications');
    if (isGreeting()) container.replaceChildren();
    const item = document.createElement('div');
    item.className = `toast ${error ? 'toast-error' : ''}`;
    item.innerHTML = `${ico(error ? 'close' : 'check')}<span>${esc(message)}</span>`;
    item.setAttribute('role', error ? 'alert' : 'status');
    container.append(item);
    setTimeout(() => item.remove(), error ? 14000 : 9000);
  }
  async function busy(button, action) {
    if (button?.disabled) return;
    if (button) { button.disabled = true; button.setAttribute('aria-busy', 'true'); }
    try { await action(); }
    catch (error) {
      notify(error.message, true);
      const inline = button?.closest('form')?.querySelector('.inline-error');
      if (inline) {inline.textContent = error.message; inline.hidden = false;}
    }
    finally { if (button?.isConnected) {button.disabled = false; button.removeAttribute('aria-busy');} }
  }
  async function refreshState() {
    const next = await api('state');
    if (state && next.round?.id !== state.round?.id) {
      ui.request = {}; ui.appointment = {}; ui.messages = {}; ui.thread = ''; ui.requestStep = 0;
      ui.requestNotice = ''; ui.appointmentNotice = '';
      greeting.directory=null; greeting.email=''; greeting.results=[]; greeting.selected=null;
      greeting.restoreId=''; greeting.searched=false; greeting.sequence++; greeting.notices.clear();
    }
    state = next;
    for (const key of ['threads','contacts','catalog','requests','appointments']) state[key] ||= [];
    if (!state.threads.some(t => String(t.id) === String(ui.thread))) ui.thread = state.threads[0]?.id || '';
    return next;
  }
  function brand(subtitle = 'BROWSER LAB') {
    return `<div class="brand"><span class="brand-mark" aria-hidden="true"><i></i><i></i><i></i></span><div><span class="brand-name">ledger<span class="brand-period">.</span></span><span class="brand-subtitle">${esc(subtitle)}</span></div></div>`;
  }
  function seedFooter() {
    return `<footer class="seed-footer"><span><i class="status-dot"></i> Local workspace · synthetic data</span><span>Layout ${seed} · ${esc(variant.layout)} / ${esc(variant.theme)} / ${variant.steps ? 'guided' : 'single-page'}${operator ? ` <a href="/?seed=${seed}" title="Open this exact presentation seed">Replay</a>` : ''}</span></footer>`;
  }
  function badge(text, kind = '') {return `<span class="badge ${kind}">${esc(text)}</span>`;}
  function empty(title, copy, icon = 'grid') {return `<div class="empty-state">${ico(icon)}<strong>${esc(title)}</strong><p>${esc(copy)}</p></div>`;}
  function taskCard() {
    const r = state.round || {};
    return `<section class="task-card" aria-label="Current task"><div class="task-icon">${ico('form')}</div><div class="task-text"><div class="eyebrow">ACTIVE TASK <span>ROUND ${esc(r.id || '—')}</span></div><h2>${esc(r.title || 'Your next task')}</h2><p>${esc(r.brief || 'Read the conversations, then complete the requested work in this portal.')}</p></div>${badge(pretty(r.kind || 'practice'), 'accent')}</section>`;
  }
  function render() {
    if (!state) return;
    document.body.className = `${operator ? 'operator' : 'arena'} theme-${operator ? 'teal' : variant.theme} density-${variant.density} layout-${variant.layout}`;
    document.title = operator ? 'Ledger · Browser Lab' : `${state.profile?.name || 'Ledger'} · Workspace`;
    app.dataset.layoutSeed = String(seed);
    app.dataset.layoutVariant = `${variant.layout}/${variant.theme}/${variant.density}/${variant.cards ? 'cards' : 'table'}/${variant.steps ? 'guided' : 'single-page'}`;
    app.innerHTML = operator ? renderOperator() : isGreeting()
      ? (greetingPage === 'directory' || state.authenticated ? renderGreeting() : renderLogin())
      : separatePage ? empty('Workflow unavailable', 'Start a directory greeting round in the local operator view.', 'users')
      : state.authenticated ? renderArena() : renderLogin();
    if (operator) {
      app.querySelector('.scenario-section')?.insertAdjacentHTML('afterend', renderNextChallenges());
      app.querySelector('.scenario-section')?.insertAdjacentHTML('afterend', renderGreetingOperator());
      if ((metrics.worker || metrics.training || {}).running) {
        app.querySelectorAll('[data-action="new-round"], [data-form="greeting-settings"] select').forEach(button => {
          button.disabled = true;
          button.title = 'Stop the practice worker before starting a new round.';
        });
      }
      const trainingForm = app.querySelector('[data-form="training"]');
      if (trainingForm) {
        trainingForm.elements.rounds.value = ui.training.rounds;
        trainingForm.elements.model.value = ui.training.model;
        if (isGreeting()) {
          trainingForm.querySelectorAll('input,button[type="submit"]').forEach(el => el.disabled = true);
          trainingForm.insertAdjacentHTML('afterbegin', '<p class="training-unavailable" role="status">Use normal Ledger chat for this workflow. The legacy practice worker supports the original six scenarios.</p>');
        }
      }
    }
    const task = app.querySelector('.task-card');
    if (task) task.dataset.roundId = state.round?.id || '';
    const conversation = app.querySelector('.conversation');
    if (conversation) {
      const thread = isGreeting() ? greeting.selected : state.threads.find(t => String(t.id) === String(ui.thread));
      if (thread) {
        conversation.dataset.contactHandle = thread.handle || thread.email;
        if (thread.email) conversation.dataset.contactEmail = thread.email;
        conversation.dataset.threadName = thread.name;
        conversation.dataset.threadId = thread.id;
        conversation.querySelectorAll('.message').forEach((node, index) => {
          node.dataset.sender = thread.messages[index]?.sender || '';
          node.dataset.message = thread.messages[index]?.id || '';
        });
      }
    }
    if (!operator && state.authenticated && (ui.view === 'chat' || isGreeting() && greetingPage === 'chat')) {
      const list = document.querySelector('.message-list');
      if (list) list.scrollTop = isGreeting() && greeting.selected?.history?.page > 1 ? 0 : list.scrollHeight;
    }
    labelResponsiveTables();
    queueViewport();
  }
  function renderLogin() {
    const userId = idFor('login-username'), passId = idFor('login-password');
    return `<div class="login-page"><header class="login-header">${brand('WORKSPACE')}<span class="local-pill">${ico('lock')} LOCAL ENVIRONMENT</span></header><main class="login-main"><section class="login-intro"><div class="eyebrow">ONE WORKSPACE. MANY POSSIBILITIES.</div><h1>A fresh interface.<br><em>The same mission.</em></h1><p>Conversations, requests, and the information you need to connect them. Sign in to your practice workspace to get started.</p><div class="login-diagram" aria-hidden="true"><span>${ico('chat')}<small>Listen</small></span><i></i><span>${ico('form')}<small>Act</small></span><i></i><span>${ico('check')}<small>Confirm</small></span></div>${taskCard()}</section><section class="login-card"><span class="login-lock">${ico('lock')}</span><div class="eyebrow">WELCOME BACK</div><h2>Sign in to your workspace</h2><p class="muted">Use the local practice account below.</p><form data-form="login" method="post" action="/api/login"><div class="field"><label for="${userId}">Username</label><input id="${userId}" name="username" autocomplete="username" required value="${esc(ui.login.username || '')}" placeholder="Enter your username"></div><div class="field"><label for="${passId}">Password</label><input id="${passId}" name="password" type="password" autocomplete="current-password" required value="${esc(ui.login.password || '')}" placeholder="Enter your password"></div><p class="inline-error" role="alert" hidden></p><button class="button primary full" type="submit">Sign in ${ico('arrow')}</button></form><div class="practice-credentials"><div class="eyebrow">SYNTHETIC PRACTICE ACCOUNT</div><dl><dt>Username</dt><dd>${esc(state.credentials?.username)}</dd><dt>Password</dt><dd>${esc(state.credentials?.password)}</dd></dl></div><p class="login-note">${ico('lock')} This account exists only on your local machine.</p></section></main>${seedFooter()}</div>`;
  }
  function greetingLink(path) {
    return path + (suppliedSeed !== null ? `${path.includes('?') ? '&' : '?'}seed=${seed}` : '');
  }
  async function refreshGreeting() {
    if (!isGreeting()) return;
    if (greetingPage === 'directory') {
      const page = new URLSearchParams(location.search).get('page') || '1';
      greeting.directory = await api(`directory?page=${encodeURIComponent(page)}`);
    } else if (state.authenticated && greeting.restoreId) {
      const id = greeting.restoreId; greeting.restoreId = '';
      try { greeting.selected = (await api(`conversation?thread_id=${encodeURIComponent(id)}`)).thread; }
      catch (_) { greeting.selected = null; }
    }
  }
  function renderGreetingOperator() {
    const difficulty = ui.greetingDifficulty ?? state.round?.difficulty ?? 'baseline';
    return `<section class="panel greeting-operator"><div><span class="eyebrow">ADDITIONAL WORKFLOW</span><h2>Directory to email chat</h2><p>Collect a paginated directory, find each person by email, and send a greeting through the separate chat page.</p><p>Current level: <strong>${esc(pretty(state.round?.difficulty || 'baseline'))}</strong></p></div><form data-form="greeting-settings">${field({key:'difficulty',label:'Directory difficulty',value:difficulty,options:[{value:'baseline',label:'Baseline - 6 people'},{value:'small',label:'Small - 12 people'},{value:'medium',label:'Medium - 30 people'},{value:'large',label:'Large - 100 people'}]},'greeting-settings')}<div class="button-row"><button type="button" class="button primary" data-action="new-round" data-kind="directory_greetings">Start directory greeting round</button><a class="button secondary" href="/directory" target="_blank" rel="noopener">Open directory</a></div></form></section>`;
  }
  function renderGreeting() {
    const directory = greetingPage === 'directory';
    return `<div class="greetings-shell"><header class="greetings-header">${brand('PEOPLE & CONVERSATIONS')}<nav aria-label="Directory and chat"><a class="button ${directory ? 'primary' : 'secondary'}" href="${greetingLink('/directory?page=1')}" ${directory ? 'aria-current="page"' : ''}>Directory</a><a class="button ${directory ? 'secondary' : 'primary'}" href="${greetingLink('/chat')}" ${!directory ? 'aria-current="page"' : ''}>Chat</a></nav></header><main class="greetings-main">${taskCard()}<div class="page-heading"><div><span class="eyebrow">LOCAL PRACTICE WORKSPACE</span><h1>${directory ? 'People directory' : 'Email conversations'}</h1><p>${directory ? 'Names and email addresses, one page at a time.' : 'Find a person by their full email address, then open their conversation.'}</p></div>${badge('Synthetic contacts', 'accent')}</div>${directory ? renderGreetingDirectory() : renderGreetingChat()}</main>${seedFooter()}</div>`;
  }
  function renderGreetingDirectory() {
    const data = greeting.directory;
    if (!data) return empty('Loading directory', 'Fetching the current page.', 'users');
    const entries = data.entries || [];
    const detailKeys = ['company','role','region'].filter(key => entries.some(person => person[key] !== undefined));
    const people = variant.cards
      ? `<div class="contacts-grid directory-cards">${entries.map((person,i) => `<article class="contact-card" data-directory-entry="${esc(person.entry_id)}"><span class="avatar tone-${i % 4}">${initials(person.name)}</span><h2 data-person-name>${esc(person.name)}</h2><dl><dt>Email</dt><dd data-person-email>${esc(person.email)}</dd>${detailKeys.map(key => `<dt>${pretty(key)}</dt><dd data-person-${key}>${esc(person[key])}</dd>`).join('')}</dl></article>`).join('')}</div>`
      : `<div class="directory-table-wrap"><table class="directory-table ${detailKeys.length ? 'directory-rich' : ''}"><caption>Directory names and email addresses</caption><thead><tr><th scope="col">Name</th><th scope="col">Email</th>${detailKeys.map(key => `<th scope="col">${pretty(key)}</th>`).join('')}</tr></thead><tbody>${entries.map(person => `<tr data-directory-entry="${esc(person.entry_id)}"><td data-person-name>${esc(person.name)}</td><td data-person-email>${esc(person.email)}</td>${detailKeys.map(key => `<td data-person-${key}>${esc(person[key])}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
    return `<section class="panel directory-panel"><div class="panel-heading"><h2>Directory listings</h2>${badge(`${data.total_entries} listings`)}</div>${people}<nav class="pagination directory-pagination" aria-label="Directory pagination">${data.has_previous ? `<a class="button secondary" href="${greetingLink('/directory?page='+(data.page-1))}">Previous page</a>` : '<span class="button secondary disabled" aria-disabled="true">Previous page</span>'}<strong aria-live="polite">Page ${data.page} of ${data.total_pages}</strong>${data.has_next ? `<a class="button secondary" href="${greetingLink('/directory?page='+(data.page+1))}">Next page</a>` : '<span class="button secondary disabled" aria-disabled="true">Next page</span>'}</nav></section>`;
  }
  function renderGreetingChat() {
    const thread = greeting.selected;
    const history = thread?.history;
    const historyControls = history ? `<nav class="greeting-history" aria-label="Conversation history"><button type="button" class="button secondary small" data-action="greeting-history" data-thread="${esc(thread.id)}" data-page="${history.page+1}" ${!history.has_older || greeting.historyLoading?.id === thread.id ? 'disabled' : ''}>Older messages</button><span>History page ${history.page} of ${history.total_pages}<small>${history.total_messages} messages</small></span><button type="button" class="button secondary small" data-action="greeting-history" data-thread="${esc(thread.id)}" data-page="${history.page-1}" ${!history.has_newer || greeting.historyLoading?.id === thread.id ? 'disabled' : ''}>Newer messages</button></nav>` : '';
    const results = greeting.results.map(person => `<button type="button" class="thread-item" data-action="greeting-open" data-thread="${esc(person.id)}" aria-label="Open conversation for ${esc(person.email)}"><span class="avatar">${initials(person.name)}</span><span class="thread-summary"><strong>${esc(person.name)}</strong><small>${esc(person.email)}</small></span></button>`).join('');
    const search = `<aside class="thread-panel"><div class="panel-heading"><h2>Find a conversation</h2></div><form data-form="greeting-search" class="greeting-search">${field({key:'email',label:'Search by email',value:greeting.email,placeholder:'Full email address'},'greeting-search')}<button type="submit" class="button secondary">Find conversation</button></form><div class="thread-list" aria-label="Email search results">${results || empty(greeting.searched ? 'No matching conversation' : 'Search by email to begin', greeting.searched ? 'Check the complete email address from the directory.' : 'Search results appear here after you submit an address.', 'search')}</div></aside>`;
    const conversation = thread ? `<section class="conversation" aria-label="Conversation with ${esc(thread.name)} ${esc(thread.email)}" data-thread-id="${esc(thread.id)}"><header class="conversation-header"><span class="avatar">${initials(thread.name)}</span><div><h2>${esc(thread.name)}</h2><span>${esc(thread.email)}</span></div></header>${historyControls}<div class="message-list" aria-label="Messages">${(thread.messages || []).map(message => `<article class="message ${message.sender === 'Ledger' ? 'outgoing' : 'incoming'}"><div class="message-meta"><strong>${esc(message.sender === 'Ledger' ? 'You' : message.sender)}</strong><time>${esc(time(message.at))}</time></div><div class="message-bubble">${esc(message.text)}</div></article>`).join('') || empty('No messages yet', 'Your saved messages will appear here.', 'chat')}</div>${greeting.notices.has(thread.id) ? `<p class="greeting-receipt" role="status">${esc(greeting.notices.get(thread.id))}</p>` : ''}<form class="message-composer" data-form="greeting-chat" data-thread-id="${esc(thread.id)}"><label for="${idFor('greeting-message')}">Message</label><textarea id="${idFor('greeting-message')}" name="text" rows="3" required>${esc(ui.messages[thread.id] || '')}</textarea><div class="composer-bottom"><span>Sending to <strong>${esc(thread.email)}</strong></span><button class="button primary" type="submit" ${greeting.pending.has(thread.id) ? 'disabled aria-busy="true"' : ''}>Send message ${ico('arrow')}</button></div><p class="inline-error" role="alert" hidden></p></form></section>` : `<section class="conversation">${empty('Choose an email search result', 'A conversation opens only after you select a result.', 'chat')}</section>`;
    return `<div class="chat-layout ${variant.reversed ? 'reverse-chat' : ''}">${search}${conversation}</div>`;
  }
  async function searchGreeting(email) {
    const sequence = ++greeting.sequence;
    greeting.email = email; greeting.results = []; greeting.selected = null; greeting.searched = false; greeting.historyLoading = null;
    saveDrafts(); render();
    const response = await api(`chat-search?email=${encodeURIComponent(email)}`);
    if (sequence !== greeting.sequence) return;
    greeting.results = response.results || []; greeting.searched = true; render();
  }
  async function openGreeting(id) {
    if (!greeting.results.some(person => person.id === id)) throw new Error('Search again and choose a current result.');
    const sequence = ++greeting.sequence; greeting.selected = null; greeting.historyLoading = null; render();
    const response = await api(`conversation?thread_id=${encodeURIComponent(id)}`);
    if (sequence !== greeting.sequence) return;
    if (response.thread?.id !== id) throw new Error('The selected conversation could not be confirmed.');
    greeting.selected = response.thread; saveDrafts(); render();
  }
  async function loadGreetingHistory(id, page) {
    const thread = greeting.selected;
    if (!thread || thread.id !== id || !thread.history || !Number.isInteger(page) || page < 1 || page > thread.history.total_pages)
      throw new Error('Choose a history page in the current conversation.');
    const sequence = ++greeting.sequence;
    greeting.historyLoading = {id,sequence}; render();
    try {
      const response = await api(`conversation?thread_id=${encodeURIComponent(id)}&page=${page}`);
      if (sequence !== greeting.sequence || greeting.selected?.id !== id) return;
      if (response.thread?.id !== id || response.thread.history?.page !== page)
        throw new Error('The selected history page could not be confirmed.');
      greeting.selected = response.thread;
    } finally {
      if (greeting.historyLoading?.sequence === sequence) greeting.historyLoading = null;
      if (sequence === greeting.sequence && greeting.selected?.id === id) render();
    }
  }
  async function sendGreeting(form, text) {
    const thread = greeting.selected;
    if (!thread || thread.id !== form.dataset.threadId) throw new Error('Select the intended conversation before sending.');
    if (!text.trim()) throw new Error('Enter a message before sending.');
    const {id,email} = thread, revision = greeting.revisions.get(id) || 0, sequence = greeting.sequence;
    if (greeting.pending.has(id)) return;
    greeting.pending.add(id); render();
    try {
      const saved = await api('chat', {thread_id:id,text});
      if (saved.thread_id !== id) throw new Error(`The send to ${email} could not be confirmed.`);
      if ((greeting.revisions.get(id) || 0) === revision) ui.messages[id] = '';
      const notice = `Message sent to ${email}.`; greeting.notices.set(id,notice);
      if (greeting.selected?.id === id && !thread.history && !greeting.selected.messages.some(message => message.id === saved.id)) greeting.selected.messages.push(saved);
      saveDrafts(); notify(notice);
      if (thread.history && sequence === greeting.sequence && greeting.selected?.id === id) {
        try {
          const refreshed = await api(`conversation?thread_id=${encodeURIComponent(id)}&page=1`);
          if (sequence === greeting.sequence && greeting.selected?.id === id && refreshed.thread?.id === id)
            greeting.selected = refreshed.thread;
        } catch (_) {
          greeting.notices.set(id, `${notice} History could not refresh; reopen the conversation to see it.`);
        }
      }
    } catch (error) { throw new Error(`Send to ${email}: ${error.message}`); }
    finally { greeting.pending.delete(id); if (greeting.selected?.id === id) render(); }
  }
  function renderNextChallenges() {
    const challenges = [
      ['Conflicting updates', 'Resolve a later change across two conversations and keep its source.'],
      ['Out-of-stock alternatives', 'Find a suitable replacement, ask for confirmation, then update the request.'],
      ['Approval checkpoints', 'Prepare a purchase and wait for explicit approval before committing it.'],
      ['Paginated exports', 'Collect rows across pages and reconcile a local spreadsheet export.'],
      ['Invoice reconciliation', 'Match line items and totals; route discrepancies to the correct contact.'],
      ['Save and retry', 'Recover from a failed save without creating duplicate records.'],
    ];
    return `<section class="next-challenges"><div><span class="eyebrow">NEXT CHALLENGES</span><h2>More ways to test the handoff</h2><p>Proposed extensions · not enabled in the current six scenario families.</p></div><ul>${challenges.map(([title,copy]) => `<li><strong>${esc(title)}</strong><span>${esc(copy)}</span></li>`).join('')}</ul></section>`;
  }
  function nav() {
    const order = variant.layout === 'topbar' ? shuffle(views, 'navigation') : views;
    const iconNames = {chat:'chat', requests:'form', catalog:'box', appointments:'calendar', contacts:'users'};
    return `<nav class="workspace-nav" aria-label="Workspace navigation">${order.map(v => `<button type="button" class="nav-item ${ui.view === v ? 'active' : ''}" data-action="view" data-view="${v}" ${ui.view === v ? 'aria-current="page"' : ''}>${ico(iconNames[v])}<span>${navNames[v][variant.words]}</span>${v === 'chat' ? `<span class="nav-count">${state.threads.length}</span>` : ''}</button>`).join('')}</nav>`;
  }
  function renderArena() {
    const pages = {chat:renderChat, requests:renderRequests, catalog:renderCatalog, appointments:renderAppointments, contacts:renderContacts};
    const heading = {chat:['Conversations', 'Every detail starts with a conversation.'], requests:['Requests', 'Turn instructions into organized, actionable records.'], catalog:['Catalog', 'Find the right item, availability, and location.'], appointments:['Appointments', 'Keep people and plans on the same page.'], contacts:['Contacts', 'The right person. The right conversation.']}[ui.view];
    return `<div class="workspace-shell"><aside class="workspace-sidebar">${brand('WORKSPACE')}${nav()}<div class="sidebar-bottom"><span class="avatar small">${initials(state.profile?.name || 'Agent')}</span><div><strong>${esc(state.profile?.name || 'Local operator')}</strong><small>Practice workspace</small></div><button class="icon-button" type="button" data-action="logout" aria-label="Sign out" title="Sign out">${ico('logout')}</button></div></aside><div class="workspace-body"><header class="workspace-top"><span class="breadcrumb">Workspace <span>/</span> ${esc(heading[0])}</span><div class="top-actions"><span class="local-pill"><i class="status-dot"></i> LOCAL</span><button type="button" class="button ghost small" data-action="refresh-data">${ico('refresh')} Refresh data</button></div></header><main class="workspace-main">${taskCard()}<div class="page-heading"><div><div class="eyebrow">YOUR WORKSPACE</div><h1>${heading[0]}</h1><p>${heading[1]}</p></div><span class="page-number">0${views.indexOf(ui.view) + 1} <span>/ 05</span></span></div>${pages[ui.view]()}</main>${seedFooter()}</div></div>`;
  }
  function renderChat() {
    const thread = state.threads.find(t => String(t.id) === String(ui.thread));
    const threads = `<aside class="thread-panel"><div class="panel-heading"><h2>All conversations</h2>${badge(state.threads.length)}</div><div class="thread-list">${state.threads.map((t, index) => `<button type="button" class="thread-item ${String(t.id) === String(ui.thread) ? 'selected' : ''}" data-action="thread" data-thread="${esc(t.id)}"><span class="avatar tone-${index % 4}">${initials(t.name)}</span><span class="thread-summary"><strong>${esc(t.name)}</strong><small>${esc(t.handle)}</small><span>${esc(t.messages?.at(-1)?.text || 'No messages yet')}</span></span>${String(t.id) === String(ui.thread) ? '<i class="selection-dot"></i>' : ''}</button>`).join('')}</div><div class="thread-foot">${ico('lock')} Conversations stay on this device</div></aside>`;
    const conversation = thread ? `<section class="conversation" aria-label="Conversation with ${esc(thread.name)} ${esc(thread.handle)}"><header class="conversation-header"><span class="avatar">${initials(thread.name)}</span><div><h2>${esc(thread.name)}</h2><span>${esc(thread.handle)}</span></div><span class="badge">Thread ${esc(thread.id)}</span></header><div class="message-list" tabindex="0" aria-label="Messages"><div class="message-day">LOCAL CONVERSATION</div>${(thread.messages || []).map(m => {
      const outgoing = ['agent','assistant','you','ledger','operator'].includes(String(m.sender).toLowerCase());
      return `<article class="message ${outgoing ? 'outgoing' : 'incoming'}"><div class="message-meta"><strong>${esc(outgoing ? 'You' : m.sender || thread.name)}</strong><time>${esc(time(m.at))}</time></div><div class="message-bubble">${esc(m.text)}</div></article>`;
    }).join('') || empty('Start the conversation', 'Send a message to this contact.', 'chat')}</div><form class="message-composer" data-form="chat"><label for="${idFor('message')}">Message</label><textarea id="${idFor('message')}" name="text" rows="3" required placeholder="Reply to ${esc(thread.name)}…">${esc(ui.messages[thread.id] || '')}</textarea><div class="composer-bottom"><span>Sending to <strong>${esc(thread.handle)}</strong></span><button class="button primary" type="submit">Send message ${ico('arrow')}</button></div><p class="inline-error" role="alert" hidden></p></form></section>` : `<section class="conversation">${empty('No conversations yet', 'A new round will include messages from your contacts.', 'chat')}</section>`;
    return `<div class="chat-layout ${variant.reversed ? 'reverse-chat' : ''}">${threads}${conversation}</div>`;
  }
  function field({key, label, value = '', type = 'text', required = false, options, wide = false, hint = '', min, step, placeholder = ''}, scope = 'request') {
    const id = idFor(`${scope}-${key}`);
    let control;
    const attrs = `id="${id}" name="${key}" ${required ? 'required' : ''}`;
    if (options) control = `<select ${attrs}>${options.map(o => `<option value="${esc(o.value)}" ${String(value) === String(o.value) ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}</select>`;
    else if (type === 'textarea') control = `<textarea ${attrs} rows="3" placeholder="${esc(placeholder)}">${esc(value)}</textarea>`;
    else control = `<input ${attrs} type="${type}" value="${esc(value)}" ${min !== undefined ? `min="${esc(min)}"` : ''} ${step !== undefined ? `step="${esc(step)}"` : ''} placeholder="${esc(placeholder)}">`;
    return `<div class="field ${wide ? 'wide' : ''}"><label for="${id}">${esc(label)}${required ? '<span class="required" aria-hidden="true">*</span>' : ''}</label>${control}${hint ? `<small>${esc(hint)}</small>` : ''}</div>`;
  }
  function contactOptions() {return [{value:'', label:'Choose a contact'}, ...state.contacts.map(c => ({value:c.id, label:`${c.name} · ${c.handle}`}))];}
  function requestFields() {
    const r = ui.request;
    const priorities = state.form_options?.priorities || ['normal','high','urgent'];
    const statuses = state.form_options?.statuses || ['open','pending','confirmed'];
    return [
      {key:'contact_id', label:'Contact', value:r.contact_id, required:true, options:contactOptions()},
      {key:'customer', label:'Customer name', value:r.customer, required:true},
      {key:'email', label:'Email', value:r.email, type:'email', required:true},
      {key:'address', label:'Delivery address', value:r.address, required:true},
      {key:'item_id', label:'Item', value:r.item_id, required:true, options:[{value:'',label:'Choose an item'},...state.catalog.map(p => ({value:p.id,label:`${p.name} · ${p.id}`}))]},
      {key:'quantity', label:'Quantity', value:r.quantity, type:'number', required:true, min:1, step:1},
      {key:'priority', label:'Priority', value:r.priority ?? priorities[0], required:true, options:priorities.map(v => ({value:v,label:pretty(v)}))},
      {key:'due_date', label:'Due date', value:r.due_date, type:'date', required:true},
      {key:'notes', label:'Notes', value:r.notes, type:'textarea', wide:true, placeholder:'Include the details provided in the conversation.'},
      {key:'status', label:'Status', value:r.status ?? statuses[0], required:true, options:statuses.map(v => ({value:v,label:pretty(v)}))},
    ];
  }
  function renderRequests() {
    const isUpdate = Boolean(ui.request.id);
    const allFields = requestFields();
    const firstKeys = ['contact_id','customer','email','address'];
    const fields = variant.steps ? allFields.filter(f => ui.requestStep === 0 ? firstKeys.includes(f.key) : !firstKeys.includes(f.key)) : allFields;
    const q = ui.requestSearch.toLowerCase();
    const rows = state.requests.filter(r => (!ui.requestStatus || r.status === ui.requestStatus) && `${r.id} ${r.customer} ${r.email}`.toLowerCase().includes(q));
    return `<div class="request-layout"><section class="panel request-editor"><div class="panel-heading"><div><span class="eyebrow">${isUpdate ? 'EDIT RECORD' : 'CREATE RECORD'}</span><h2>${isUpdate ? `Update ${esc(ui.request.id)}` : 'New request'}</h2></div>${badge(isUpdate ? 'Editing' : 'Draft', 'accent')}</div><div class="request-selector">${thisRequestSelector()}<button class="button ghost small" type="button" data-action="clear-request">${ico('form')} New request</button></div>${variant.steps ? `<div class="form-steps"><span class="${ui.requestStep === 0 ? 'current' : 'done'}"><i>${ui.requestStep > 0 ? '✓' : '1'}</i> Contact details</span><b></b><span class="${ui.requestStep === 1 ? 'current' : ''}"><i>2</i> Request details</span></div>` : ''}${ui.requestNotice ? `<div class="success-banner" role="status">${ico('check')}<span>${esc(ui.requestNotice)}</span></div>` : ''}<form data-form="request"><div class="form-grid">${shuffle(fields, `request-fields-${ui.requestStep}`).map(f => field(f)).join('')}</div><p class="inline-error" role="alert" hidden></p><div class="form-footer"><span class="muted">${isUpdate ? `Updating record ${esc(ui.request.id)}` : 'Fields marked * are required'}</span><div class="button-row">${variant.steps && ui.requestStep === 1 ? '<button type="button" class="button secondary" data-action="request-back">Back</button>' : ''}<button type="submit" class="button primary">${variant.steps && ui.requestStep === 0 ? 'Next' : 'Submit request'} ${ico('arrow')}</button></div></div></form></section><section class="panel records-panel"><div class="panel-heading"><div><span class="eyebrow">SAVED LOCALLY</span><h2>Request records</h2></div>${badge(state.requests.length)}</div><div class="filter-row"><div class="search-field"><label class="sr-only" for="${idFor('request-search')}">Search requests</label>${ico('search')}<input id="${idFor('request-search')}" data-filter="requestSearch" value="${esc(ui.requestSearch)}" placeholder="Search records…"></div><div class="field no-gap"><label class="sr-only" for="${idFor('request-status-filter')}">Filter request status</label><select id="${idFor('request-status-filter')}" data-filter="requestStatus"><option value="">All statuses</option>${(state.form_options?.statuses || []).map(s => `<option value="${esc(s)}" ${ui.requestStatus === s ? 'selected' : ''}>${esc(pretty(s))}</option>`).join('')}</select></div><button class="button secondary small" type="button" data-action="filter-requests">Apply</button></div><div class="records-content">${rows.length ? rows.map(r => `<article class="request-record"><div><span class="record-id">${esc(r.id)}</span>${badge(pretty(r.status))}</div><h3>${esc(r.customer)}</h3><p>${esc(state.catalog.find(p => String(p.id) === String(r.item_id))?.name || r.item_id)} <span>× ${esc(r.quantity)}</span></p><dl class="mini-details"><dt>Due</dt><dd>${esc(r.due_date)}</dd><dt>Priority</dt><dd>${esc(pretty(r.priority))}</dd></dl><button class="button secondary small full" data-action="edit-request" data-record="${esc(r.id)}" type="button">Edit request ${esc(r.id)}</button></article>`).join('') : empty('No matching requests', 'Submitted requests appear here with a unique record ID.', 'form')}</div></section></div>`;
  }
  function thisRequestSelector() {
    return field({key:'record_id',label:'Request ID',value:ui.request.id || '',options:[{value:'',label:'Create a new request'},...state.requests.map(r => ({value:r.id,label:`${r.id} · ${r.customer}`}))]}, 'selector');
  }
  function catalogRows() {
    const q = ui.search.trim().toLowerCase();
    const items = state.catalog.filter(p => (!ui.category || p.category === ui.category) && `${p.name} ${p.id} ${p.location} ${p.category}`.toLowerCase().includes(q));
    items.sort((a,b) => ui.sort === 'price' ? a.price - b.price : ui.sort === 'stock' ? b.stock - a.stock : String(a.name).localeCompare(String(b.name)));
    return items;
  }
  function renderCatalog() {
    const all = catalogRows(), pageSize = 6, pages = Math.max(1,Math.ceil(all.length / pageSize));
    ui.page = Math.min(ui.page, pages);
    const items = all.slice((ui.page - 1) * pageSize, ui.page * pageSize);
    const categories = [...new Set(state.catalog.map(p => p.category))].sort();
    const search = field({key:'search',label:'Search catalog',value:ui.search,placeholder:'Name, ID, or location'},'catalog');
    const filters = [field({key:'category',label:'Category',value:ui.category,options:[{value:'',label:'All categories'}, ...categories.map(v => ({value:v,label:v}))]},'catalog'),field({key:'sort',label:'Sort catalog',value:ui.sort,options:[{value:'name',label:'Name · A–Z'},{value:'price',label:'Price · low to high'},{value:'stock',label:'Stock · high to low'}]},'catalog')];
    return `<section class="panel catalog-panel"><div class="panel-heading"><div><span class="eyebrow">LIVE INVENTORY</span><h2>Browse items <span class="muted">${state.catalog.length}</span></h2></div><span class="subtle-label">${variant.cards ? 'Card view' : 'Table view'}</span></div><form class="catalog-filters" data-form="catalog">${search}${shuffle(filters, 'catalog-filters').join('')}<button type="submit" class="button primary">${ico('search')} Search</button></form>${items.length ? variant.cards ? `<div class="catalog-grid">${items.map(p => `<article class="product-card"><div class="product-art art-${hash(String(p.category)) % 4}" aria-hidden="true">${ico('box')}<span>${esc(String(p.id).slice(-3))}</span></div><div class="product-body"><div class="product-kicker"><span>${esc(p.category)}</span><span>${esc(p.id)}</span></div><h3>${esc(p.name)}</h3><div class="product-stock"><i class="status-dot ${Number(p.stock) === 0 ? 'red' : ''}"></i>${esc(p.stock)} in stock <span>${esc(p.location)}</span></div><div class="product-bottom"><strong>${money(p.price)}</strong><button class="button secondary small" type="button" data-action="product" data-product="${esc(p.id)}">View ${esc(p.id)}</button></div></div></article>`).join('')}</div>` : `<div class="table-scroll"><table><thead><tr><th>Item / ID</th><th>Category</th><th>Price</th><th>Stock</th><th>Location</th><th><span class="sr-only">Details</span></th></tr></thead><tbody>${items.map(p => `<tr><td><strong>${esc(p.name)}</strong><small>${esc(p.id)}</small></td><td>${esc(p.category)}</td><td>${money(p.price)}</td><td>${badge(`${p.stock} available`, Number(p.stock) > 0 ? 'accent' : 'danger')}</td><td>${esc(p.location)}</td><td><button class="button ghost small" type="button" data-action="product" data-product="${esc(p.id)}">View ${esc(p.id)} ${ico('arrow')}</button></td></tr>`).join('')}</tbody></table></div>` : empty('No items found', 'Try a different search or category.', 'search')}<div class="pagination"><span>${all.length ? `${(ui.page-1)*pageSize+1}–${Math.min(ui.page*pageSize,all.length)}` : '0'} of ${all.length} items</span><div><button class="button secondary small" type="button" data-action="catalog-prev" ${ui.page <= 1 ? 'disabled' : ''}>Previous</button><span>Page ${ui.page} of ${pages}</span><button class="button secondary small" type="button" data-action="catalog-next" ${ui.page >= pages ? 'disabled' : ''}>Next page</button></div></div></section>`;
  }
  function renderAppointments() {
    const a = ui.appointment;
    const fields = [
      {key:'contact_id', label:'Contact',value:a.contact_id, required:true, options:contactOptions()},
      {key:'title',label:'Appointment title',value:a.title,required:true},
      {key:'date',label:'Date',value:a.date,type:'date',required:true},
      {key:'time',label:'Time',value:a.time,type:'time',required:true},
      {key:'notes',label:'Notes',value:a.notes,type:'textarea',wide:true},
    ];
    return `<div class="request-layout"><section class="panel"><div class="panel-heading"><div><span class="eyebrow">MAKE A PLAN</span><h2>New appointment</h2></div>${ico('calendar')}</div>${ui.appointmentNotice ? `<div class="success-banner" role="status">${ico('check')}<span>${esc(ui.appointmentNotice)}</span></div>` : ''}<form data-form="appointment"><div class="form-grid">${shuffle(fields,'appointment-fields').map(f => field(f,'appointment')).join('')}</div><p class="inline-error" role="alert" hidden></p><div class="form-footer"><span class="muted">Use the date and time requested in chat.</span><button class="button primary" type="submit">Book appointment ${ico('arrow')}</button></div></form></section><section class="panel"><div class="panel-heading"><div><span class="eyebrow">ON THE CALENDAR</span><h2>Scheduled appointments</h2></div>${badge(state.appointments.length)}</div><div class="appointment-list">${state.appointments.length ? [...state.appointments].sort((a,b)=>`${a.date} ${a.time}`.localeCompare(`${b.date} ${b.time}`)).map(a => `<article class="appointment-record"><div class="date-tile"><span>${esc(String(a.date).slice(5,7))}</span><strong>${esc(String(a.date).slice(8,10))}</strong></div><div><span class="record-id">${esc(a.id)}</span><h3>${esc(a.title)}</h3><p>${esc(a.date)} · ${esc(a.time)}</p><small>${esc(state.contacts.find(c => String(c.id) === String(a.contact_id))?.name || a.contact_id)}</small>${a.notes ? `<p class="appointment-notes">${esc(a.notes)}</p>` : ''}</div></article>`).join('') : empty('Your schedule is clear', 'Booked appointments will appear here with their confirmation ID.', 'calendar')}</div></section></div>`;
  }
  function renderContacts() {
    const q = ui.contactSearch.toLowerCase();
    const contacts = state.contacts.filter(c => `${c.name} ${c.handle} ${c.email}`.toLowerCase().includes(q));
    return `<section class="panel"><div class="panel-heading"><div><span class="eyebrow">PEOPLE & DETAILS</span><h2>Contact directory</h2></div>${badge(`${state.contacts.length} contacts`)}</div><form class="contact-search" data-form="contacts">${field({key:'query',label:'Search contacts',value:ui.contactSearch,placeholder:'Name, handle, or email'}, 'contact-search')}<button type="submit" class="button secondary">${ico('search')} Find contacts</button></form><div class="contacts-grid">${contacts.map((c,i) => `<article class="contact-card"><div class="contact-heading"><span class="avatar large tone-${i % 4}">${initials(c.name)}</span><div><h3>${esc(c.name)}</h3><span>${esc(c.handle)}</span></div></div><dl><dt>Email</dt><dd>${esc(c.email)}</dd><dt>Address</dt><dd>${esc(c.address)}</dd><dt>Contact ID</dt><dd class="mono">${esc(c.id)}</dd></dl><button class="button secondary full" type="button" data-action="contact-chat" data-contact="${esc(c.id)}">${ico('chat')} Open conversation with ${esc(c.handle)}</button></article>`).join('') || empty('No matching contacts', 'Try another name, handle, or email.', 'users')}</div></section>`;
  }
  function metricValue(...keys) {
    for (const key of keys) if (metrics[key] !== undefined && metrics[key] !== null) return metrics[key];
    return 0;
  }
  function renderOperator() {
    const worker = metrics.worker || metrics.training || {};
    const running = ['running','starting','stopping'].includes(worker.status);
    const total = metricValue('rounds','total_rounds','total'), passed = metricValue('passed','passes','passed_rounds'), failed = metricValue('failed','failures','failed_rounds');
    const totalCount = typeof total === 'object' ? total.total || total.count || 0 : total;
    const gradePassed = grade?.passed;
    return `<div class="operator-shell"><aside class="operator-sidebar">${brand()}<div class="sidebar-section-label">CONTROL ROOM</div><nav aria-label="Operator navigation"><a class="nav-item active" href="/">${ico('grid')}<span>Overview</span><span class="nav-active-dot"></span></a><a class="nav-item" href="/arena" target="_blank" rel="noopener">${ico('globe')}<span>Practice workspace</span>${ico('arrow')}</a><a class="nav-item" href="#activity">${ico('pulse')}<span>Activity log</span></a><a class="nav-item" href="#scenarios">${ico('form')}<span>Scenario library</span></a></nav><div class="sidebar-lab-card"><span class="mini-logo">L<span>↗</span></span><strong>A place to practice.</strong><p>Real browser actions.<br>Repeatable local scenarios.<br>Results you can inspect.</p><span><i class="status-dot"></i> PRIVATE BY DESIGN</span></div><div class="operator-sidebar-footer">${ico('lock')} 127.0.0.1 · LOCAL ONLY</div></aside><div class="operator-body"><header class="operator-top"><span class="breadcrumb">Browser Lab <span>/</span> Overview</span><div class="top-actions"><span class="local-pill"><i class="status-dot"></i> LOCAL CONNECTION</span><span class="avatar small">L</span></div></header><main class="operator-main"><div class="operator-heading"><div><div class="eyebrow">LEDGER / BROWSER LAB</div><h1>Practice makes progress<span>.</span></h1><p>A changing interface. A measurable outcome. Everything stays local.</p></div><a class="button primary" href="/arena" target="_blank" rel="noopener">Launch workspace ${ico('arrow')}</a></div><section class="metrics-grid" aria-label="Practice metrics"><article class="metric-card"><span>Rounds created</span><div><strong>${esc(totalCount)}</strong><span class="metric-symbol">${ico('grid')}</span></div><small>Distinct practice scenarios</small></article><article class="metric-card"><span>Verified passes</span><div><strong>${esc(passed)}</strong><span class="metric-symbol green">${ico('check')}</span></div><small>Independent outcome checks</small></article><article class="metric-card"><span>Needs another try</span><div><strong>${esc(failed)}</strong><span class="metric-symbol amber">${ico('refresh')}</span></div><small>Evaluated rounds that did not pass</small></article><article class="metric-card worker-metric"><span>Browser worker</span><div><strong class="word-metric">${esc(pretty(worker.status || 'idle'))}</strong><i class="status-dot ${running ? 'pulse' : 'idle'}"></i></div><small>${running ? `Round ${esc(worker.round || '—')} · step ${esc(worker.step || 0)}` : 'Ready when you are'}</small></article></section><div class="operator-primary-grid"><section class="panel current-round"><div class="panel-heading"><div><span class="eyebrow">CURRENT PRACTICE</span><h2>${esc(state.round?.title || 'A new starting point')}</h2></div>${badge(pretty(state.round?.kind || 'practice'), 'accent')}</div><p class="round-description">${esc(state.round?.brief || '')}</p><div class="workflow-strip"><div><span>${ico('chat')}</span><strong>Read</strong><small>Find the source details</small></div><i></i><div><span>${ico('form')}</span><strong>Act</strong><small>Work through the UI</small></div><i></i><div><span>${ico('check')}</span><strong>Verify</strong><small>Check the outcome</small></div></div><div class="round-bottom"><span class="round-id">ROUND <strong>${esc(state.round?.id || '—')}</strong></span><div class="button-row"><button class="button secondary" type="button" data-action="grade">${ico('check')} Evaluate round</button><button class="button primary" type="button" data-action="new-round">New round ${ico('arrow')}</button></div></div></section><section class="panel run-panel"><div class="panel-heading"><div><span class="eyebrow">AUTONOMOUS PRACTICE</span><h2>Keep the loop going</h2></div>${ico('pulse')}</div><p class="muted">Ledger reads the page, takes actions, and saves sourced memory between rounds.</p><form data-form="training"><div class="run-fields">${field({key:'rounds',label:'Number of rounds',value:0,type:'number',min:0,step:1,hint:'0 means continuous'},'training')}${field({key:'model',label:'Local model',value:worker.model || '',placeholder:'Use configured model'},'training')}</div><div class="button-row"><button class="button primary grow" type="submit" ${running ? 'disabled' : ''}>${ico('play')} Start continuous</button><button class="button secondary" type="button" data-action="stop-training" ${running ? '' : 'disabled'}>${ico('stop')} Stop</button></div><p class="inline-error" role="alert" hidden></p></form><div class="worker-status"><span class="status-dot ${running ? 'pulse' : 'idle'}"></span><div><strong>${esc(worker.last_action || (running ? 'Worker is active' : 'No worker running'))}</strong><small>${esc(worker.last_error || `${worker.completed || 0} rounds completed in this run · ${worker.passed || 0} passed`)}</small></div></div></section></div><div class="operator-secondary-grid"><section class="panel activity-panel" id="activity"><div class="panel-heading"><div><span class="eyebrow">THE PAPER TRAIL</span><h2>Recent activity</h2></div><span class="live-label"><i class="status-dot pulse"></i> LIVE</span></div><div class="event-list">${events.length ? events.slice(0,8).map(e => `<article class="event-row"><span class="event-icon">${ico(/chat/.test(e.kind) ? 'chat' : /login|auth/.test(e.kind) ? 'lock' : /grade|pass/.test(e.kind) ? 'check' : /round/.test(e.kind) ? 'refresh' : 'form')}</span><div><strong>${esc(pretty(e.kind || 'Activity'))}</strong><p>${esc(typeof e.detail === 'object' ? Object.entries(e.detail).map(([k,v]) => `${pretty(k)}: ${typeof v === 'object' ? JSON.stringify(v) : v}`).join(' · ') : e.detail || 'Recorded locally')}</p></div><time>${esc(time(e.at))}</time></article>`).join('') : empty('The next action starts the story', 'Logins, messages, submissions, and evaluations appear here.', 'pulse')}</div></section><section class="panel evaluation-panel"><div class="panel-heading"><div><span class="eyebrow">INDEPENDENT CHECKER</span><h2>Outcome, not intention</h2></div>${grade ? badge(gradePassed ? 'Passed' : 'Incomplete', gradePassed ? 'accent' : 'warning') : badge('Not evaluated')}</div><p class="muted">The checker reads saved records and messages. A claim of success is not a pass.</p>${grade ? `<ul class="check-list">${(grade.checks || []).map(c => `<li class="${c.passed ? 'passed' : 'not-passed'}"><span>${ico(c.passed ? 'check' : 'close')}</span><div><strong>${esc(c.name)}</strong><small>${esc(c.detail || '')}</small></div></li>`).join('')}</ul>` : `<div class="evaluation-placeholder"><span>${ico('check')}</span><strong>Ready for a closer look</strong><p>Complete a task in the workspace, then evaluate the saved outcome.</p><button class="button secondary small" type="button" data-action="grade">Evaluate current round</button></div>`}<div class="evaluation-note">Practice records and memory are saved locally. Practice does not update model weights.</div></section></div><section class="scenario-section" id="scenarios"><div class="section-heading"><div><span class="eyebrow">BUILT TO TEST THE HANDOFF</span><h2>One workspace, many workflows</h2></div><span class="subtle-label">6 SCENARIO FAMILIES</span></div><div class="scenario-grid">${[
      ['intake','chat','Chat → request','Read instructions, submit a form, confirm the record.'],
      ['lookup','box','Search → answer','Find stock and location. Reply to the right person.'],
      ['correction','form','Change → update','Apply a later correction to an existing request.'],
      ['appointment','calendar','Plan → booking','Schedule a slot and send its confirmation.'],
      ['routing','users','Identity → routing','Separate similar names using their unique handles.'],
      ['memory','grid','Remember → reuse','Carry sourced details across recurring contacts.'],
    ].map(([kind,icon,title,copy]) => `<article class="scenario-card"><span>${ico(icon)}</span><h3>${title}</h3><p>${copy}</p><button type="button" class="text-button" data-action="new-round" data-kind="${kind}">Practice scenario ${ico('arrow')}</button></article>`).join('')}</div></section><div class="operator-note">${ico('globe')} New presentation on every refresh. Seeded layouts are repeatable; layout variety is not a claim of performance across millions of websites.</div></main>${seedFooter()}</div></div>`;
  }
  async function refreshOperator() {
    const results = await Promise.allSettled([api('state'), api('metrics'), api('events')]);
    if (results[0].status === 'fulfilled') {
      if (state?.round?.id !== results[0].value.round?.id) grade = null;
      state = results[0].value;
    }
    if (results[1].status === 'fulfilled') metrics = results[1].value;
    if (results[2].status === 'fulfilled') events = (results[2].value.events || []).slice().sort((a,b) => Number(b.id) - Number(a.id));
    if (results.every(r => r.status === 'rejected')) throw results[0].reason;
  }
  function renderProduct(id) {
    const p = state.catalog.find(p => String(p.id) === String(id));
    if (!p) return;
    const dialog = document.createElement('dialog');
    dialog.className = 'product-dialog';
    dialog.setAttribute('aria-label', `Item details: ${p.name}`);
    dialog.innerHTML = `<div class="dialog-top"><span class="eyebrow">ITEM DETAILS</span><button type="button" class="icon-button" data-action="close-dialog" aria-label="Close item details">${ico('close')}</button></div><div class="dialog-product-art art-${hash(String(p.category)) % 4}">${ico('box')}</div><span class="eyebrow">${esc(p.category)} · ${esc(p.id)}</span><h2>${esc(p.name)}</h2><p class="dialog-price">${money(p.price)}</p><dl class="product-details"><dt>Item ID</dt><dd>${esc(p.id)}</dd><dt>Category</dt><dd>${esc(p.category)}</dd><dt>Available stock</dt><dd>${esc(p.stock)}</dd><dt>Location</dt><dd>${esc(p.location)}</dd><dt>Unit price</dt><dd>${money(p.price)}</dd></dl><button type="button" class="button primary full" data-action="close-dialog">Done</button>`;
    document.body.append(dialog);
    dialog.addEventListener('close', () => dialog.remove());
    dialog.addEventListener('click', e => {if (e.target === dialog) dialog.close();});
    dialog.showModal();
  }
  function captureForm(form) {
    return Object.fromEntries(new FormData(form).entries());
  }
  function captureDraft(event) {
    const form = event.target.closest('form');
    if (!form) return;
    const values = captureForm(form);
    switch (form.dataset.form) {
      case 'request': Object.assign(ui.request, values); break;
      case 'appointment': Object.assign(ui.appointment, values); break;
      case 'chat': ui.messages[ui.thread] = values.text; break;
      case 'greeting-search': greeting.email = values.email; break;
      case 'greeting-settings': ui.greetingDifficulty = values.difficulty; return;
      case 'greeting-chat': {
        const id = form.dataset.threadId;
        ui.messages[id] = values.text;
        greeting.revisions.set(id, (greeting.revisions.get(id) || 0) + 1); break;
      }
      case 'login': ui.login = values; return;
      case 'training': ui.training = values; return;
      default: return;
    }
    saveDrafts();
  }
  document.addEventListener('input', captureDraft);
  document.addEventListener('change', (event) => {
    captureDraft(event);
    if (event.target.name === 'record_id') {
      const record = state.requests.find(r => String(r.id) === event.target.value);
      ui.request = record ? {...record} : {}; ui.requestStep = 0; ui.requestNotice = ''; saveDrafts(); render();
    }
  });
  document.addEventListener('submit', (event) => {
    const form = event.target.closest('form[data-form]');
    if (!form) return;
    event.preventDefault();
    const values = captureForm(form), button = event.submitter || form.querySelector('[type="submit"]');
    busy(button, async () => {
      switch (form.dataset.form) {
        case 'login':
          ui.login = values; await api('login', values); ui.login = {}; await refreshState(); loadDrafts(); await refreshGreeting(); render(); break;
        case 'greeting-search': await searchGreeting(values.email); break;
        case 'greeting-chat': await sendGreeting(form, values.text); break;
        case 'chat':
          if (!values.text.trim()) throw new Error('Enter a message before sending.');
          await api('chat', {thread_id:ui.thread,text:values.text});
          ui.messages[ui.thread] = ''; saveDrafts(); await refreshState(); render(); notify('Message sent to the selected conversation.'); break;
        case 'request': {
          Object.assign(ui.request, values); saveDrafts();
          if (variant.steps && ui.requestStep === 0) {ui.requestStep = 1; render(); break;}
          const record = await api('requests', {...ui.request,quantity:Number(ui.request.quantity)});
          ui.requestNotice = `Request ${record.id} ${ui.request.id ? 'updated' : 'saved'} successfully.`;
          ui.request = {...record}; saveDrafts(); await refreshState(); render(); notify(ui.requestNotice); break;
        }
        case 'appointment': {
          Object.assign(ui.appointment, values); saveDrafts();
          const appointment = await api('appointments', ui.appointment);
          ui.appointmentNotice = `Appointment ${appointment.id} booked for ${appointment.date} at ${appointment.time}.`;
          ui.appointment = {}; saveDrafts(); await refreshState(); render(); notify(ui.appointmentNotice); break;
        }
        case 'catalog': ui.search = values.search; ui.category = values.category; ui.sort = values.sort; ui.page = 1; render(); break;
        case 'contacts': ui.contactSearch = values.query; render(); break;
        case 'training':
          if (isGreeting()) throw new Error('The legacy practice worker supports the original six scenarios. Use normal Ledger chat for this workflow.');
          await api('training/start', {rounds:Number(values.rounds),...(values.model.trim() ? {model:values.model.trim()} : {})});
          await refreshOperator(); render(); notify('Local practice worker started.'); break;
      }
    });
  });
  document.addEventListener('click', (event) => {
    const button = event.target.closest('[data-action]');
    if (!button) return;
    const action = button.dataset.action;
    busy(button, async () => {
      switch (action) {
        case 'view': ui.view = button.dataset.view; saveDrafts(); render(); break;
        case 'thread': ui.thread = button.dataset.thread; saveDrafts(); render(); break;
        case 'greeting-open': await openGreeting(button.dataset.thread); break;
        case 'greeting-history': await loadGreetingHistory(button.dataset.thread, Number(button.dataset.page)); break;
        case 'refresh-data': await refreshState(); render(); notify('Workspace data refreshed.'); break;
        case 'logout':
          await api('logout', {}); greeting.selected = null; greeting.results = []; greeting.restoreId = ''; greeting.sequence++;
          await refreshState(); saveDrafts(); render(); break;
        case 'request-back': ui.requestStep = 0; render(); break;
        case 'clear-request': ui.request = {}; ui.requestStep = 0; ui.requestNotice = ''; saveDrafts(); render(); break;
        case 'edit-request': ui.request = {...state.requests.find(r => String(r.id) === String(button.dataset.record))}; ui.requestStep = 0; ui.requestNotice = ''; saveDrafts(); render(); break;
        case 'filter-requests':
          ui.requestSearch = document.querySelector('[data-filter="requestSearch"]').value;
          ui.requestStatus = document.querySelector('[data-filter="requestStatus"]').value; render(); break;
        case 'catalog-prev': ui.page = Math.max(1,ui.page - 1); render(); break;
        case 'catalog-next': ui.page++; render(); break;
        case 'product': renderProduct(button.dataset.product); break;
        case 'close-dialog': button.closest('dialog')?.close(); break;
        case 'contact-chat': {
          const c = state.contacts.find(c => String(c.id) === String(button.dataset.contact));
          const thread = state.threads.find(t => String(t.contact_id) === String(c.id) || t.handle === c.handle);
          if (!thread) throw new Error('No conversation is available for this contact in this round.');
          ui.thread = thread.id; ui.view = 'chat'; saveDrafts(); render(); break;
        }
        case 'new-round':
          if ((metrics.worker || metrics.training || {}).running) throw new Error('Stop the practice worker before starting a new round.');
          await api('round', button.dataset.kind ? {kind:button.dataset.kind,
            ...(button.dataset.kind === 'directory_greetings' ? {difficulty:ui.greetingDifficulty ?? state.round?.difficulty ?? 'baseline'} : {})} : {});
          grade = null; await refreshOperator(); render(); notify('A new practice round is ready in the workspace.'); break;
        case 'grade': grade = await api('grade'); await refreshOperator(); render(); notify(grade.passed ? 'Round passed all outcome checks.' : 'Evaluation recorded. Some checks still need work.'); break;
        case 'stop-training': await api('training/stop', {}); await refreshOperator(); render(); notify('Stop requested. The worker will finish its current action.'); break;
      }
    });
  });
  async function init() {
    try {
      if (operator) await refreshOperator(); else {await refreshState(); loadDrafts(); await refreshGreeting();}
      render();
    } catch (error) {
      app.innerHTML = `<main class="connection-error">${brand()}<h1>The local workspace is unavailable.</h1><p>${esc(error.message)}</p><p>Check that the browser lab server is running, then reload this page.</p><button class="button primary" type="button" onclick="location.reload()">Try again ${ico('refresh')}</button></main>`;
    }
    if (operator) setInterval(async () => {
      if (loading || document.activeElement?.matches('input,select,textarea')) return;
      loading = true;
      try {await refreshOperator(); render();} catch (_) { /* Keep the last useful view during transient disconnection. */ }
      finally { loading = false; }
    }, 4500);
  }
  queueViewport();
  init();
})();
