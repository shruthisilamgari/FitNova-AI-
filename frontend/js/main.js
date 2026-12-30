import { html, mount, $ } from './core/dom.js';
import { t, setLanguage } from './core/i18n.js';
import { start, go, here } from './core/router.js';
import { state, loadMe, loadMeta, leave } from './core/store.js';
import { get, onSignedOut, startSync, net, onNet } from './core/api.js';
import { renderShell, refreshShell, setUnread, closePanel } from './shell.js';
import { loading, problem, toast } from './core/ui.js';
import { startReminders, stopReminders } from './core/reminders.js';

const page = name => () => import(`./pages/${name}.js`);
const open = { open: true };
/** [address, page module, options]. "open" pages work without signing in; "pick" names the export to use. */
const routes = [
  ['/', page('landing'), { ...open, title: 'FitNova AI' }], ['/login', page('auth'), { ...open, pick: 'login', title: 'Sign in' }], ['/register', page('auth'), { ...open, pick: 'register', title: 'Create your account' }],
  ['/forgot', page('auth'), { ...open, pick: 'forgot', title: 'Reset your password' }], ['/reset', page('auth'), { ...open, pick: 'reset', title: 'Reset your password' }], ['/consent', page('auth'), { ...open, pick: 'consent', title: 'Guardian approval' }],
  ['/privacy', page('privacy'), { ...open, title: 'Privacy' }], ['/welcome', page('onboarding'), { bare: true, title: 'Set up FitNova' }],
  ['/app', page('dashboard'), { title: 'Dashboard' }], ['/app/profile', page('profile'), { title: 'My Profile' }],
  ['/app/fitness', page('fitness'), { title: 'AI Fitness Planner' }], ['/app/fitness/:id', page('session'), { title: 'Workout' }],
  ['/app/workouts', page('workouts'), { title: 'Workout Library' }], ['/app/workouts/:slug', page('workouts'), { pick: 'detail', title: 'Exercise' }],
  ['/app/nutrition', page('nutrition'), { title: 'AI Nutrition Planner' }], ['/app/recipes', page('recipes'), { title: 'FitNova Recipe Library' }], ['/app/recipes/:slug', page('recipe'), { title: 'Recipe' }],
  ['/app/meals', page('meals'), { title: 'Meal Tracker' }], ['/app/reminders', page('reminders'), { title: 'Meal Reminders' }], ['/app/water', page('water'), { title: 'Water Tracker' }],
  ['/app/activity', page('activity'), { title: 'Activity and Sports' }], ['/app/devices', page('devices'), { title: 'Connected Devices' }], ['/app/progress', page('progress'), { title: 'Progress Analytics' }],
  ['/app/challenges', page('challenges'), { title: 'Challenges' }], ['/app/vision', page('vision'), { title: 'Vision Board' }], ['/app/companion', page('companion'), { title: 'AI Fitness Companion' }],
  ['/app/videos', page('videos'), { title: 'YouTube Workout Assistant' }], ['/app/form', page('form'), { title: 'AI Workout Form Detective' }], ['/app/scanner', page('scanner'), { title: 'Food Scanner' }],
  ['/app/plans', page('plans'), { title: 'Subscription Plans' }], ['/app/settings', page('settings'), { title: 'Settings' }],
];
const setTitle = text => { document.title = text === 'FitNova AI' ? text : `${t(text)} · FitNova AI`; };

async function show(hit, ctx, current) {
  document.querySelectorAll('dialog[open]').forEach(d => d.close());
  if (!hit) {
    const { head } = await import('./core/ui.js');
    const body = html`<div class="center stack" style="padding:12vh 20px;align-items:center">${head({ title: t('We could not find that page'), text: t('The address may have changed.') })}<a class="btn primary" href=${state.me ? '/app' : '/'}>${t('Go home')}</a></div>`;
    mount(state.me?.onboarded ? renderShell() : $('#app'), body);
    setTitle('Page not found');
    return;
  }
  const { opts } = hit, inApp = !opts.open && !opts.bare;
  const host = inApp ? renderShell() : $('#app');
  if (innerWidth < 760) closePanel();
  if (!opts.keep) scrollTo(0, 0);
  setTitle(opts.title);
  const slow = setTimeout(() => current() && mount(host, loading(inApp ? 3 : 1)), 160);
  let node;
  try {
    const mod = await hit.load();
    if (!current()) return;
    node = await (opts.pick ? mod[opts.pick] : mod.default)(ctx);
  } catch (e) {
    node = html`<div class="card">${problem(e, () => show(hit, ctx, current))}</div>`;
  } finally { clearTimeout(slow); }
  if (!current()) return;
  mount(host, node);
  if (inApp) { host.classList.remove('enter'); void host.offsetWidth; host.classList.add('enter'); }
  if (navigated) host.querySelector('h1[tabindex]')?.focus({ preventScroll: true });
  navigated = true;
}
let navigated = false;

function guard(hit) {
  if (!hit) return null;
  const { opts, pattern } = hit, me = state.me;
  if (opts.open) return me && !me.is_demo && ['/', '/login', '/register'].includes(pattern) ? (me.onboarded ? '/app' : '/welcome') : null;
  if (!me) return `/login?next=${encodeURIComponent(here())}`;
  if (!me.onboarded && pattern !== '/welcome') return '/welcome';
  return null;
}

export async function signedIn({ next } = {}) {
  await loadMe();
  startReminders();
  startSync();
  get('/notifications').then(n => setUnread(n.unread)).catch(() => {});
  return go(state.me.onboarded ? next || '/app' : '/welcome', { replace: true });
}
onSignedOut(async () => {
  if (!state.me) return;
  stopReminders();
  await leave({ expired: true });
  toast(t('Please sign in again.'), { ico: 'lock' });
  go('/login', { replace: true });
});

async function boot() {
  // The server decides who is signed in. The note in this browser only saves visitors on the public pages a pointless question.
  let lang = (navigator.language || 'en').slice(0, 2), ask = /^\/(app|welcome)\b/.test(location.pathname);
  try { lang = localStorage.getItem('fn-lang') || lang; ask ||= localStorage.getItem('fn-in') === '1'; } catch { ask = true; }
  await setLanguage(lang);
  await loadMeta().catch(() => {});
  if (ask) {
    try { await loadMe(); startReminders(); startSync(); get('/notifications').then(n => setUnread(n.unread)).catch(() => {}); } catch (e) { if (e.status === 401) await leave({ expired: true }); }
  }
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').then(r => {
    r.addEventListener('updatefound', () => {
      const next = r.installing;
      next?.addEventListener('statechange', () => { if (next.state === 'installed' && navigator.serviceWorker.controller) toast(t('A new version of FitNova is ready.'), { ico: 'refresh', action: t('Update'), onAction: () => { next.postMessage('activate'); setTimeout(() => location.reload(), 400); } }); });
    });
  }).catch(e => console.warn('Service worker not registered', e));
  await start({ routes, show, before: guard });
}
let wasOnline = net.online;
onNet(n => { if (n.online && !wasOnline && state.me) { toast(t('Back online.'), { ico: 'cloud' }); } wasOnline = n.online; });
addEventListener('fn:refresh', refreshShell);
boot().catch(e => {
  console.error(e);
  mount($('#app'), html`<div class="center" style="padding:20vh 20px"><h1>${t('FitNova could not start')}</h1><p style="margin:12px 0 20px">${t('Check your connection and try again.')}</p><button class="btn primary" onclick=${() => location.reload()}>${t('Try again')}</button></div>`);
});
