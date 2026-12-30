import * as idb from './idb.js';
import { t } from './i18n.js';
import { SyncQueue } from './sync.js';
import { uid } from './dom.js';

export class ApiError extends Error {
  constructor(status, body) {
    const e = body?.error ?? {};
    super(e.message || 'Something went wrong. Please try again.');
    Object.assign(this, { status, code: e.code ?? 'http', fields: e.fields ?? {}, plan: e.plan, feature: e.feature, info: e });
  }
}
export class Offline extends Error { constructor() { super('You are offline. Connect to the internet and try again.'); this.code = 'offline'; } }

const listeners = new Set();
export const net = { online: navigator.onLine, pending: [], cachedAt: null };
export const onNet = fn => { listeners.add(fn); return () => listeners.delete(fn); };
const tell = () => listeners.forEach(fn => fn(net));
function setOnline(v) {
  if (net.online === v) return;
  net.online = v;
  tell();
  if (v) queue.flush();
}
addEventListener('online', () => setOnline(true));
addEventListener('offline', () => setOnline(false));

let member = null;
/** Changes carry the id of the member who made them, so one account never receives another's on a shared device. */
export const setMember = id => { member = id; };

async function raw(method, path, body, headers = {}) {
  const form = body instanceof FormData;
  let r;
  try {
    r = await fetch(`/api${path}`, {
      method, credentials: 'same-origin',
      headers: { 'X-FitNova': '1', ...(member ? { 'X-FitNova-Member': member } : {}), ...(body && !form ? { 'Content-Type': 'application/json' } : {}), ...headers },
      body: body ? (form ? body : JSON.stringify(body)) : undefined,
    });
  } catch { setOnline(false); throw new Offline(); }
  setOnline(true);
  return r;
}

export const queue = new SyncQueue(
  { all: () => idb.all('queue'), put: v => idb.put('queue', v), del: k => idb.del('queue', k) },
  e => { if (e.member !== member) throw new Offline(); return raw(e.method, e.path, e.body, { 'Idempotency-Key': e.id, 'X-FitNova-At': new Date(e.at).toISOString() }); },
  list => { net.pending = list; tell(); });

let signedOut = () => {};
export const onSignedOut = fn => { signedOut = fn; };

async function answer(r) {
  const body = await r.json().catch(() => null);
  if (r.ok) return body;
  if (r.status === 401) signedOut(body);
  throw new ApiError(r.status, body);
}

/** Reads. The last good answer is kept on the device and shown, marked as saved earlier, when offline. */
export async function get(path, { cache = true } = {}) {
  try {
    const body = await answer(await raw('GET', path));
    if (cache) idb.put('cache', { body, at: Date.now() }, path).catch(() => {});
    net.cachedAt = null;
    return body;
  } catch (e) {
    if (!(e instanceof Offline) || !cache) throw e;
    const hit = await idb.get('cache', path).catch(() => null);
    if (!hit) throw e;
    net.cachedAt = hit.at;
    tell();
    return hit.body;
  }
}

/** Writes that need the server's answer. */
export const send = async (method, path, body, headers) => answer(await raw(method, path, body, headers));

/**
 * Writes that may wait (water, meals, ticks). Returns the server's answer, or {pending: true} once stored on this device.
 * label is what the person sees in the list of waiting changes.
 */
export async function save(method, path, body, label) {
  const id = uid();
  if (net.online && !net.pending.length) {
    try { return await send(method, path, body, { 'Idempotency-Key': id }); } catch (e) { if (!(e instanceof Offline)) throw e; }
  }
  await queue.add({ id, method, path, body, label, member });
  if (net.online) {
    await queue.flush();
    if (!net.pending.some(p => p.id === id)) return { replayed: true };
  }
  return { pending: true };
}

export async function startSync() {
  net.pending = await queue.list().catch(() => []);
  tell();
  if (net.online && net.pending.length) await queue.flush();
}
setInterval(() => { if (net.pending.some(p => !p.problem)) queue.flush(); }, 30000);

/** Removes what this browser saved. After an expired session, unsent changes stay until their owner signs in again. */
export async function forgetDevice({ keepQueue = false } = {}) {
  await Promise.all([idb.clear('cache'), keepQueue ? null : idb.clear('queue')]).catch(() => {});
  net.pending = [];
  tell();
}

/** Sends a file with progress. Resolves to the server's answer. */
export function upload(path, form, onProgress) {
  return new Promise((ok, no) => {
    const x = new XMLHttpRequest();
    x.open('POST', `/api${path}`);
    x.setRequestHeader('X-FitNova', '1');
    x.upload.onprogress = e => e.lengthComputable && onProgress?.(e.loaded / e.total);
    x.onerror = () => no(new Offline());
    x.onload = () => {
      let body = null;
      try { body = JSON.parse(x.responseText); } catch { /* no body */ }
      if (x.status < 300) ok(body); else no(new ApiError(x.status, body));
    };
    x.send(form);
  });
}

/** Reads a newline-separated JSON stream, calling onLine for each entry. */
export async function stream(path, body, onLine, signal) {
  let r;
  try {
    r = await fetch(`/api${path}`, { method: 'POST', credentials: 'same-origin', signal, headers: { 'X-FitNova': '1', 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  } catch (e) { if (e.name === 'AbortError') throw e; setOnline(false); throw new Offline(); }
  if (!r.ok) return answer(r);
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = '';
  for (;;) {
    const { done, value } = await reader.read();
    rest += value ?? '';
    const lines = rest.split('\n');
    rest = lines.pop();
    lines.filter(Boolean).forEach(l => onLine(JSON.parse(l)));
    if (done) return null;
  }
}
export const message = e => t(e?.info?.template ?? e?.message ?? 'Something went wrong. Please try again.', e?.info?.params);
