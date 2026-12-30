import { html, mount, live, $, debounce } from './core/dom.js';
import { icon } from './core/icons.js';
import { bloom } from './core/bloom.js';
import { t, when, plural } from './core/i18n.js';
import { get, send, net, onNet, queue } from './core/api.js';
import { state, onMe, patchProfile, guarded } from './core/store.js';
import { themeChoice, applyTheme } from './core/theme.js';
import { modal, seg, petal, oops, act, empty, toast } from './core/ui.js';
import { go } from './core/router.js';

/** Every destination in the app: path, label, icon, colour family. */
export const PLACES = {
  home: ['/app', 'Dashboard', 'home', 'main'], profile: ['/app/profile', 'My Profile', 'user', 'challenge'],
  fitness: ['/app/fitness', 'AI Fitness Planner', 'dumbbell', 'move'], nutrition: ['/app/nutrition', 'AI Nutrition Planner', 'bowl', 'nutrition'],
  recipes: ['/app/recipes', 'Recipe Books', 'book', 'nutrition'], workouts: ['/app/workouts', 'Workout Library', 'library', 'move'],
  videos: ['/app/videos', 'YouTube Workout Assistant', 'video', 'ai'], form: ['/app/form', 'AI Workout Form Detective', 'pose', 'ai'],
  scanner: ['/app/scanner', 'Food Scanner', 'scan', 'ai'], meals: ['/app/meals', 'Meal Tracker', 'plate', 'nutrition'],
  reminders: ['/app/reminders', 'Meal Reminders', 'bell', 'nutrition'], water: ['/app/water', 'Water Tracker', 'drop', 'wellness'],
  activity: ['/app/activity', 'Activity and Sports', 'ball', 'move'], progress: ['/app/progress', 'Progress Analytics', 'chart', 'main'],
  challenges: ['/app/challenges', 'Challenges', 'trophy', 'challenge'], vision: ['/app/vision', 'Vision Board', 'board', 'wellness'],
  companion: ['/app/companion', 'AI Fitness Companion', 'chat', 'ai'], plans: ['/app/plans', 'Subscription Plans', 'star', 'challenge'], settings: ['/app/settings', 'Settings', 'gear', 'main'],
};
const GROUPS = [
  ['', ['home']], ['Plan', ['fitness', 'nutrition', 'recipes', 'workouts']], ['Ask AI', ['companion', 'videos', 'form', 'scanner']],
  ['Track', ['meals', 'reminders', 'water', 'activity', 'progress']], ['Grow', ['challenges', 'vision']], ['You', ['profile', 'plans', 'settings']]];
const isHere = path => (path === '/app' ? location.pathname === '/app' : location.pathname.startsWith(path));
const navLink = key => { const [path, label, ico, a] = PLACES[key]; return html`<li><a href=${path} data-a=${a} title=${t(label)} aria-current=${isHere(path) ? 'page' : null}><span class="petal">${icon(ico)}</span><span>${t(label)}</span></a></li>`; };
const brand = () => html`<a class="brand" href="/app" aria-label="FitNova AI">${bloom()}<span>FitNova <small>AI</small></span></a>`;

let railed = null;
try { railed = localStorage.getItem('fn-rail'); } catch { /* private mode */ }
const narrow = matchMedia('(max-width:1099px)');
const isRail = () => (narrow.matches ? true : railed === '1');

let shell, side, top, status, bottom;
export function renderShell() {
  if (shell?.isConnected) { refreshShell(); return $('#page'); }
  side = live(() => [brand(), html`<nav aria-label=${t('Main')}>${GROUPS.map(([title, keys]) => html`<div>${title ? html`<h2>${t(title)}</h2>` : ''}<ul>${keys.map(navLink)}</ul></div>`)}</nav>`,
    html`<footer><button class="btn quiet s wide" aria-expanded=${String(!isRail())} onclick=${toggleRail}>${icon('sidebar')}<span>${isRail() ? t('Show labels') : t('Collapse menu')}</span></button></footer>`], 'aside', 'side');
  top = live(topbar, 'header', 'topbar');
  status = live(statusBars);
  bottom = live(() => {
    const items = [['home', t('Today')], ['fitness', t('Move')], ['nutrition', t('Food')], ['progress', t('Progress')]];
    const inMore = !items.some(([k]) => isHere(PLACES[k][0]));
    return [...items.map(([k, label]) => html`<a href=${PLACES[k][0]} data-a=${PLACES[k][3]} aria-current=${isHere(PLACES[k][0]) ? 'page' : null}><span class="petal">${icon(PLACES[k][2])}</span>${label}</a>`),
      html`<button data-a="ai" onclick=${more} aria-current=${inMore ? 'page' : null}><span class="petal">${icon('menu')}</span>${t('More')}</button>`];
  }, 'nav', 'bottom');
  shell = html`<div class="shell"><a class="skip" href="#page" onclick=${e => { e.preventDefault(); $('#page').focus(); }}></a>${side}<div class="main">${top}${status}<main id="page" tabindex="-1"></main></div>${bottom}<button class="fab" data-a="ai" onclick=${() => openPanel()}>${bloom()}<span></span></button></div>`;
  shell.classList.toggle('rail', isRail());
  hideFab();
  nameParts();
  mount($('#app'), shell);
  return $('#page');
}
export function refreshShell() {
  if (!shell?.isConnected) return;
  shell.classList.toggle('rail', isRail());
  const scroll = side.querySelector('nav')?.scrollTop;
  [side, top, status, bottom].forEach(x => x.update());
  const nav = side.querySelector('nav');
  if (scroll) nav.scrollTop = scroll;
  const cur = nav.querySelector('[aria-current]');
  if (cur && (cur.offsetTop < nav.scrollTop || cur.offsetTop > nav.scrollTop + nav.clientHeight - 60)) nav.scrollTop = cur.offsetTop - 120;
  nameParts();
  hideFab();
}
/** Words outside the parts that redraw themselves, so that they also follow a change of language. */
function nameParts() {
  const fab = shell.querySelector('.fab');
  fab.setAttribute('aria-label', t('Ask your AI Fitness Companion'));
  fab.querySelector('span').textContent = t('Ask FitNova');
  shell.querySelector('.skip').textContent = t('Skip to content');
  bottom.setAttribute('aria-label', t('Quick'));
}
const hideFab = () => { shell.querySelector('.fab').hidden = location.pathname.startsWith('/app/companion') || location.pathname.startsWith('/app/vision') && innerWidth < 760; };
narrow.addEventListener('change', refreshShell);
onMe(() => refreshShell());
onNet(() => status?.update());

function toggleRail() {
  railed = isRail() ? '0' : '1';
  try { localStorage.setItem('fn-rail', railed); } catch { /* private mode */ }
  refreshShell();
}
function topbar() {
  const me = state.me, dark = document.documentElement.dataset.theme === 'dark';
  return [brand(), html`<button class="search-open" onclick=${search} aria-label=${t('Search recipes, exercises and help')}>${icon('search')}<span>${t('Search recipes, exercises and help')}</span></button>`,
    html`<button class="icon-btn end only-wide" aria-label=${dark ? t('Use light theme') : t('Use dark theme')} onclick=${() => setTheme(dark ? 'light' : 'dark')}>${icon(dark ? 'sun' : 'moon')}</button>`,
    html`<button class="icon-btn" aria-label=${unread ? `${t('Notifications')} (${unread})` : t('Notifications')} onclick=${notifications}>${icon('bell')}${unread ? html`<span class="badge-dot" aria-hidden="true">${unread}</span>` : ''}</button>`,
    html`<a class="avatar" href="/app/profile" aria-label=${t('My Profile')}>${(me?.profile.full_name ?? '?').trim()[0]?.toUpperCase()}</a>`];
}
let unread = 0;
export function setUnread(n) { unread = n; top?.update(); }
export async function setTheme(next) {
  applyTheme(next);
  top?.update();
  dispatchEvent(new CustomEvent('fn:theme'));
  try { await patchProfile({ theme: next }); } catch (e) { if (e.code !== 'offline') oops(e); }
}
export const themeSwitch = () => {
  const el = seg([['light', t('Light'), 'sun'], ['dark', t('Dark'), 'moon'], ['system', t('System'), 'system']], themeChoice(), setTheme, t('Theme'));
  return el;
};

function statusBars() {
  const bars = [], waiting = net.pending.filter(p => !p.problem), failed = net.pending.filter(p => p.problem);
  if (state.me?.is_demo) bars.push(html`<div class="status">${icon('info')}<span class="grow"><b>${t('Demo account.')}</b> ${t('Sample data, deleted after one day.')}</span><a class="link" href="/register">${t('Create my account')}</a></div>`);
  if (!net.online) bars.push(html`<div class="status" role="status">${icon('offline')}<span class="grow">${net.cachedAt ? t('You are offline. Showing what was saved on {time}.', { time: when(net.cachedAt) }) : t('You are offline. Water, meals and check-ins still work and sync later.')}</span></div>`);
  if (waiting.length || failed.length) bars.push(html`<div class="status" role="status">${icon('cloud')}<span class="grow">${waiting.length ? plural(waiting.length, '{n} change waiting to sync', '{n} changes waiting to sync') : plural(failed.length, '{n} change could not be saved', '{n} changes could not be saved')}</span><button class="link" onclick=${pending}>${t('See changes')}</button></div>`);
  if (state.me && guarded()) bars.push(html`<div class="status">${icon('shield')}<span class="grow">${t('AI features and uploads open once a parent or guardian approves.')}</span><a class="link" href="/app/profile">${t('Details')}</a></div>`);
  return bars;
}
function pending() {
  const box = live(() => net.pending.length ? html`<ul class="list">${net.pending.map(p => html`<li>${icon(p.problem ? 'alert' : 'clock')}<div class="grow"><b>${p.label}</b><br><span class="small muted">${p.problem ? t('Not saved. The server did not accept this change.') : t('Waiting')} · ${when(p.at)}</span></div><button class="btn s quiet danger" onclick=${async () => { await queue.drop(p.id); box.update(); }}>${t('Discard')}</button></li>`)}</ul>` : html`<p>${t('Everything is saved.')}</p>`);
  modal({ title: t('Changes on this device'), body: box, footer: () => [html`<button class="btn primary" disabled=${!net.online} onclick=${e => act(e, async () => { await queue.flush(true); box.update(); })}>${icon('refresh')}${t('Sync now')}</button>`] });
}

function more() {
  modal({ title: t('Everything in FitNova'), body: html`<div class="stack"><div class="center">${themeSwitch()}</div>${GROUPS.slice(1).map(([title, keys]) => html`<section><h3 class="muted" style="margin-bottom:6px">${t(title)}</h3><div class="sheet-nav">${keys.map(k => html`<a href=${PLACES[k][0]} data-a=${PLACES[k][3]}><span class="petal">${icon(PLACES[k][2])}</span>${t(PLACES[k][1])}</a>`)}</div></section>`)}</div>` });
}

const KIND = { recipe: ['bowl', 'nutrition'], exercise: ['dumbbell', 'move'], wellbeing: ['heart', 'wellness'], app: ['info', 'ai'] };
function search() {
  const out = document.createElement('div');
  const pages = q => Object.values(PLACES).filter(([, l]) => t(l).toLowerCase().includes(q) || l.toLowerCase().includes(q)).slice(0, 4);
  const run = debounce(async q => {
    if (q.length < 2) { out.replaceChildren(); return; }
    let found = [];
    try { found = await get(`/ai/search?q=${encodeURIComponent(q)}`, { cache: false }); } catch { /* page matches still work offline */ }
    const rows = [...pages(q.toLowerCase()).map(([link, l, ico, a]) => ({ link, title: t(l), ico, a })), ...found.map(f => ({ ...f, ico: (KIND[f.kind] ?? KIND.app)[0], a: (KIND[f.kind] ?? KIND.app)[1] }))];
    mount(out, rows.length ? html`<ul class="list">${rows.map(r => html`<li><a class="row nowrap grow" style="text-decoration:none;color:inherit" href=${r.link}>${petal(r.ico, { a: r.a, soft: true, size: 38 })}<b>${t(r.title)}</b></a></li>`)}</ul>` : empty({ title: t('No matches'), text: t('Try another word, such as an ingredient or an exercise.') }));
  }, 250);
  modal({ title: t('Search'), body: html`<div class="stack"><input type="search" autofocus aria-label=${t('Search')} placeholder=${t('Try “idli”, “squat” or “water”')} oninput=${e => run(e.target.value.trim())}>${out}</div>` });
}

async function notifications() {
  const box = document.createElement('div');
  modal({ title: t('Notifications'), body: box });
  try {
    const { items } = await get('/notifications');
    mount(box, items.length ? html`<ul class="list">${items.map(n => html`<li><a class="row nowrap grow" style="color:inherit;text-decoration:none" href=${n.link || '/app'}>${petal({ challenge: 'trophy', review: 'chart', reminder: 'bell' }[n.kind] ?? 'info', { a: { challenge: 'challenge', review: 'main' }[n.kind] ?? 'ai', soft: n.read, size: 38 })}<span class="grow"><b>${t(n.title, n.params)}</b>${n.detail ? html`<br><span class="small muted">${t(n.detail, n.params)}</span>` : ''}<br><span class="small muted">${when(n.created_at)}</span></span></a></li>`)}</ul>` : empty({ title: t('Nothing new'), text: t('Badges, weekly reviews and reminders appear here.') }));
    if (unread) { await send('POST', '/notifications/read'); setUnread(0); }
  } catch (e) { mount(box, html`<p>${t(e.message)}</p>`); }
}

let panel;
export async function openPanel(question) {
  if (panel?.isConnected) { panel.remove(); if (typeof question !== 'string') return; }
  const { chatView } = await import('./core/chat.js').catch(() => ({}));
  if (!chatView) { toast(t('You are offline'), { ico: 'offline' }); return; }
  panel = html`<section class="panel" data-a="ai" role="dialog" aria-label=${t('AI Fitness Companion')}><header>${bloom()}<h2 class="grow" style="font-size:1.1rem">${t('AI Fitness Companion')}</h2><button class="icon-btn s" aria-label=${t('Open full page')} title=${t('Open full page')} onclick=${() => { panel.remove(); go('/app/companion'); }}>${icon('external')}</button><button class="icon-btn s" aria-label=${t('Close')} onclick=${() => { panel.remove(); shell.querySelector('.fab')?.focus(); }}>${icon('x')}</button></header></section>`;
  panel.addEventListener('keydown', e => { if (e.key === 'Escape') { panel.remove(); shell.querySelector('.fab')?.focus(); } });
  panel.append(chatView({ ask: typeof question === 'string' ? question : '', onLink: () => innerWidth < 760 && panel.remove() }));
  document.body.append(panel);
}
export const closePanel = () => panel?.remove();
