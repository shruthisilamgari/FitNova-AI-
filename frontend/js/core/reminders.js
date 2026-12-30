import { html } from './dom.js';
import { get, save, send, message } from './api.js';
import { t, clock } from './i18n.js';
import { state, cat, patchProfile } from './store.js';
import { icon } from './icons.js';
import { toast, act } from './ui.js';
import { go } from './router.js';

/** Reminders while FitNova is open. When the server has push keys, it also sends them in the background. */
let timer = 0, plan = null, audio;
const fired = () => { try { return JSON.parse(localStorage.getItem('fn-fired') || '{}'); } catch { return {}; } };
const mark = key => { const f = fired(), today = state.me.today; const keep = Object.fromEntries(Object.entries(f).filter(([, d]) => d === today)); keep[key] = today; try { localStorage.setItem('fn-fired', JSON.stringify(keep)); } catch { /* private mode */ } };

/** Wall-clock time in the member's own time zone, whatever the device is set to. */
function nowIn(tz) {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: tz, hour: '2-digit', minute: '2-digit', hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date()).map(x => [x.type, x.value]));
  return { day: `${p.year}-${p.month}-${p.day}`, min: +p.hour * 60 + +p.minute };
}
const minutes = hhmm => +hhmm.slice(0, 2) * 60 + +hhmm.slice(3, 5);

export function chime() {
  try {
    audio ??= new AudioContext();
    audio.resume();
    [523.25, 659.25, 783.99].forEach((f, i) => {
      const o = audio.createOscillator(), g = audio.createGain(), at = audio.currentTime + i * .16;
      o.type = 'sine'; o.frequency.value = f;
      g.gain.setValueAtTime(0, at); g.gain.linearRampToValueAtTime(.16, at + .02); g.gain.exponentialRampToValueAtTime(.0008, at + .7);
      o.connect(g).connect(audio.destination); o.start(at); o.stop(at + .75);
    });
  } catch { /* sound is not available */ }
}
/** Two short pulses of the same tune are fine; vibration is ignored where the device has none. */
export const buzz = () => navigator.vibrate?.([120, 80, 120]);

export async function refreshReminders() {
  if (!state.me?.onboarded) return;
  try {
    const [r, w, c] = await Promise.all([get('/reminders'), get('/water'), get('/challenges')]);
    plan = { items: r.items, water: w, challenges: c.mine.filter(m => m.status === 'active' && m.remind_at) };
  } catch { /* keeps the last plan */ }
}
export function startReminders() {
  clearInterval(timer);
  refreshReminders();
  timer = setInterval(check, 20000);
  setInterval(refreshReminders, 15 * 60000);
}
export const stopReminders = () => clearInterval(timer);

function check() {
  const me = state.me;
  if (!plan || !me?.onboarded) return;
  const { day, min } = nowIn(me.profile.timezone);
  if (day !== me.today) { location.reload(); return; }  // a new day: load fresh plans
  const done = fired();
  for (const r of plan.items) {
    if (r.status === 'snoozed' && r.snooze_until) {
      const key = `m-${r.slot}-${r.snooze_until}`;
      if (Date.now() >= Date.parse(r.snooze_until) && !done[key]) { mark(key); ring({ kind: 'meal', slot: r.slot, title: cat('slots', r.slot), text: t('Your snoozed reminder.') }); }
    } else if (r.enabled && r.status === 'open') {
      const key = `m-${r.slot}-${r.at}`, late = min - minutes(r.at);
      if (late >= 0 && late < 10 && !done[key]) { mark(key); ring({ kind: 'meal', slot: r.slot, title: cat('slots', r.slot), text: t('Planned for {time}.', { time: clock(r.at) }) }); }
    }
  }
  const every = me.profile.water_every_minutes;
  if (every && min >= 8 * 60 && min <= 21 * 60) {
    const last = plan.water.items.at(-1)?.logged_at, since = last ? (Date.now() - Date.parse(last)) / 60000 : min - 8 * 60;
    const key = `w-${Math.floor(min / every)}`;
    if (since >= every && !done[key]) { mark(key); ring({ kind: 'water', title: t('Time for some water'), text: t('A few sips count too.') }); }
  }
  for (const c of plan.challenges) {
    const key = `c-${c.id}`, late = min - minutes(c.remind_at);
    if (!c.today_done && late >= 0 && late < 10 && !done[key]) { mark(key); ring({ kind: 'challenge', title: t(c.title), text: t(c.task) }); }
  }
}

export function ring({ kind, slot, title, text }) {
  const p = state.me.profile;
  if (p.notify_sound) chime();
  if (p.notify_vibrate) buzz();
  if (p.notify_browser && globalThis.Notification?.permission === 'granted' && document.hidden)
    navigator.serviceWorker?.ready.then(r => r.showNotification(title, { body: text, icon: '/assets/icons/icon-192.png', badge: '/assets/icons/badge.png', tag: `${kind}-${slot ?? ''}`, data: { link: { meal: '/app/reminders', water: '/app/water', challenge: '/app/challenges' }[kind] } })).catch(() => {});
  document.querySelector('.alarm')?.remove();
  const el = html`<div class="alarm" role="alertdialog" aria-label=${title} data-a=${{ meal: 'nutrition', water: 'wellness', challenge: 'challenge' }[kind]}>
    <span class="petal wiggle">${icon({ meal: 'bowl', water: 'drop', challenge: 'trophy' }[kind])}</span><div class="grow"><h3>${title}</h3><p class="small">${text}</p></div>
    <button class="icon-btn s" aria-label=${t('Close')} onclick=${() => el.remove()}>${icon('x')}</button>
    <div class="row wide">${kind === 'meal' ? [
    html`<button class="btn s fill" onclick=${e => act(e, () => answer('done'))}>${t('Done')}</button>`,
    html`<button class="btn s" onclick=${e => act(e, () => answer('snoozed'))}>${t('Snooze 15 min')}</button>`,
    html`<button class="btn s quiet" onclick=${e => act(e, () => answer('skipped'))}>${t('Skip')}</button>`]
    : html`<button class="btn s fill" onclick=${() => { el.remove(); go(kind === 'water' ? '/app/water' : '/app/challenges'); }}>${t('Open')}</button>`}</div></div>`;
  async function answer(action) {
    const r = await save('POST', `/reminders/${slot}/action`, { action, minutes: 15 }, `${title}: ${t({ done: 'Done', snoozed: 'Snoozed', skipped: 'Skipped' }[action])}`);
    el.remove();
    if (r.pending) toast(t('Saved on this device. It will sync when you are online.'), { ico: 'offline' });
    await refreshReminders();
    dispatchEvent(new CustomEvent('fn:reminders'));
  }
  document.body.append(el);
}

/** Asks for notification permission only after the member has chosen to turn notifications on. */
export async function enableNotifications() {
  if (!('Notification' in globalThis)) { toast(t('This browser does not support notifications.'), { ico: 'alert' }); return false; }
  const answer = await Notification.requestPermission();
  if (answer !== 'granted') { toast(t('Notifications are blocked. You can allow them in your browser settings.'), { ico: 'alert' }); return false; }
  const key = state.meta?.push_key;
  if (key && 'serviceWorker' in navigator && 'PushManager' in globalThis) {
    try {
      const reg = await navigator.serviceWorker.ready;
      const pad = key + '='.repeat((4 - key.length % 4) % 4), raw = atob(pad.replace(/-/g, '+').replace(/_/g, '/'));
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: Uint8Array.from(raw, c => c.charCodeAt(0)) });
      const { endpoint, keys } = sub.toJSON();
      await send('POST', '/push/subscribe', { endpoint, keys });
    } catch (e) { toast(message(e), { ico: 'alert' }); }
  }
  await patchProfile({ notify_browser: true });
  return true;
}
export async function disableNotifications() {
  const reg = await navigator.serviceWorker?.getRegistration();
  await (await reg?.pushManager?.getSubscription())?.unsubscribe();
  await send('POST', '/push/unsubscribe').catch(() => {});
  await patchProfile({ notify_browser: false });
}
