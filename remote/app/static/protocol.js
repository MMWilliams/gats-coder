// The relay transports opaque envelopes. Encryption keys stay in this browser.
const encoder = new TextEncoder();
const decoder = new TextDecoder('utf-8', {fatal: true});

export function fromBase64(value) {
  if (typeof value !== 'string' || !/^[A-Za-z0-9+/_-]*={0,2}$/.test(value)) throw new Error('Invalid encoded data.');
  const normalized = value.replace(/-/g, '+').replace(/_/g, '/');
  return Uint8Array.from(atob(normalized), c => c.charCodeAt(0));
}

export function toBase64(value) {
  let text = '';
  for (const byte of value) text += String.fromCharCode(byte);
  return btoa(text);
}

export function parsePairCode(value, origin) {
  let code = value.trim();
  if (code.startsWith('https://') || code.startsWith('http://')) {
    const link = new URL(code);
    if (link.origin !== origin) throw new Error('This connection belongs to a different Ledger server.');
    code = new URLSearchParams(link.hash.slice(1)).get('pair') || '';
  }
  if (code.length > 8192) throw new Error('The connection code is too long.');
  let pair;
  try { pair = JSON.parse(decoder.decode(fromBase64(code))); }
  catch { throw new Error('That connection code could not be read. Copy the complete code from your desktop.'); }
  if (!pair || typeof pair.url !== 'string' || new URL(pair.url).origin !== origin) {
    throw new Error('This connection belongs to a different Ledger server.');
  }
  if (typeof pair.token !== 'string' || pair.token.length < 24 || pair.token.length > 512 || /[\s\x00-\x1f]/.test(pair.token)) {
    throw new Error('The connection token is invalid.');
  }
  if (typeof pair.key !== 'string' || fromBase64(pair.key).length !== 32) throw new Error('The encryption key is invalid.');
  return {code, pair};
}

export async function importPairKey(pair) {
  return crypto.subtle.importKey('raw', fromBase64(pair.key), {name: 'AES-GCM'}, false, ['encrypt', 'decrypt']);
}

export async function seal(key, id, message) {
  const nonce = crypto.getRandomValues(new Uint8Array(12));
  const ciphertext = await crypto.subtle.encrypt({name: 'AES-GCM', iv: nonce, additionalData: encoder.encode(id)}, key, encoder.encode(JSON.stringify(message)));
  return {v: 1, nonce: toBase64(nonce), ciphertext: toBase64(new Uint8Array(ciphertext))};
}

export async function unseal(key, id, envelope) {
  if (!envelope || envelope.v !== 1 || fromBase64(envelope.nonce).length !== 12 || envelope.ciphertext.length > 3000000) {
    throw new Error('The encrypted event is not valid.');
  }
  const bytes = await crypto.subtle.decrypt({name: 'AES-GCM', iv: fromBase64(envelope.nonce), additionalData: encoder.encode(id)}, key, fromBase64(envelope.ciphertext));
  const message = JSON.parse(decoder.decode(bytes));
  if (!message || typeof message !== 'object' || Array.isArray(message)) throw new Error('The event is not valid.');
  return message;
}

export function stateLabel(state) {
  return ({queued: 'Queued', running: 'Working', awaiting_approval: 'Needs approval', paused: 'Paused', completed: 'Finished · review result', failed: 'Needs attention', cancelled: 'Cancelled'})[state] || 'Waiting';
}

const count = value => typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : null;

export function contextView(event) {
  const assessment = event.provider?.assessment || event.assessment || {};
  const telemetry = assessment.telemetry || event.telemetry || {};
  const usage = event.provider?.provider_usage || {};
  const estimated = count(telemetry.next_prompt_estimate);
  const flat = count(event.used);
  const measured = count(usage.prompt_tokens);
  const used = estimated ?? flat ?? measured;
  const limit = count(telemetry.context_limit) ?? count(event.limit) ?? count(usage.context_limit);
  const reserves = ['uncertainty_tokens', 'output_reserve', 'recovery_reserve', 'observation_reserve'].map(name => count(telemetry[name]));
  const reserved = reserves.some(value => value !== null) ? reserves.reduce((sum, value) => sum + (value ?? 0), 0) : null;
  const isEstimate = estimated !== null || flat !== null;
  const total = used === null ? null : used + (reserved ?? 0);
  return {used, limit: limit > 0 ? limit : null, reserved, total, isEstimate,
    percent: used !== null && limit > 0 ? Math.round(total / limit * 100) : null,
    checkpoints: count(event.checkpoints), state: event.state || assessment.state || 'unknown',
    reason: typeof event.reason === 'string' ? event.reason : telemetry.reason || null};
}

export function pauseExplanation(reason, requiresReview = false) {
  if (requiresReview || reason === 'uncertain_action') return 'An earlier action may have run. Review the current desktop before resuming; Ledger will ask before continuing.';
  return ({context_budget: 'Context capacity reached. Your task and saved state are retained.',
    output_limit: 'The model reached its output limit. Your task is retained for resume.',
    readback_unavailable: 'Saved source readback is required before the task can continue.',
    transcript_size: 'The conversation needs a checkpoint before continuing.',
    tool_limit: 'The action allowance was reached. Review the current result before resuming.',
    approval_denied: 'The action was declined. Review the task before choosing to resume.',
    approval_timeout: 'Approval expired. Your task is retained; a new action needs a new approval.',
    proposed: 'Ledger prepared this. Tap Start to review it; nothing is sent until you approve.'})[reason] || 'This task is paused. Review the current result and any messages before resuming.';
}
