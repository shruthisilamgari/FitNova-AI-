import { get, send, forgetDevice, setMember } from './api.js';
import { setLanguage, setUnits, t } from './i18n.js';
import { applyTheme } from './theme.js';

export const state = { me: null, meta: null };
const listeners = new Set();
export const onMe = fn => { listeners.add(fn); return () => listeners.delete(fn); };

export async function loadMeta() { state.meta ??= await get('/meta'); return state.meta; }
export async function loadMe() {
  const me = await get('/me');
  const before = state.me;
  let owner = me.id;
  try { owner = localStorage.getItem('fn-owner') ?? me.id; localStorage.setItem('fn-owner', me.id); } catch { /* private mode */ }
  if (owner !== me.id) await forgetDevice();  // someone else used this browser before
  setMember(me.id);
  state.me = me;
  if (me.profile.language !== document.documentElement.lang) await setLanguage(me.profile.language);
  setUnits(me.profile.units);
  applyTheme(me.profile.theme);
  try { localStorage.setItem('fn-in', '1'); } catch { /* private mode */ }
  listeners.forEach(fn => fn(me, before));
  return me;
}
export async function patchProfile(changes, { replan = false } = {}) {
  await send('PATCH', `/profile${replan ? '?replan=true' : ''}`, changes);
  return loadMe();
}
export async function signOut() {
  await send('POST', '/auth/logout').catch(() => {});
  await leave();
}
/** Clears everything this browser remembers about the member. An expired session keeps unsent changes for their next sign-in. */
export async function leave({ expired = false } = {}) {
  state.me = null;
  setMember(null);
  await forgetDevice({ keepQueue: expired });
  try { for (const k of ['fn-in', 'fn-fired', ...(expired ? [] : ['fn-owner'])]) localStorage.removeItem(k); } catch { /* private mode */ }
  try { sessionStorage.clear(); } catch { /* private mode */ }
}
/** Label for a fixed choice, for example cat('slots', 'morning') gives "Mid-morning snack" in the member's language. */
export const cat = (group, key) => t(state.meta?.catalogue?.[group]?.[key] ?? key ?? '');
export const cats = group => Object.keys(state.meta?.catalogue?.[group] ?? {});
export const can = feature => !!state.me?.limits?.[feature];
export const guarded = () => !!state.me?.is_minor && state.me.guardian?.status !== 'granted';
