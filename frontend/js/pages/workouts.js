/** The Workout Library: categories, search, filters, saved and recent workouts, and a page for each one with its video. */
import { html, live, debounce } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { figure } from '../core/figure.js';
import { t, num, plural, day, duration } from '../core/i18n.js';
import { get, save } from '../core/api.js';
import { state, cat, cats } from '../core/store.js';
import { act, choices, empty, head, load, petal, saved } from '../core/ui.js';
import { dose, guide, LEVEL } from '../core/exercise.js';
import { areaOf, AREA } from '../core/areas.js';
import { player, thumb } from '../core/player.js';
import { heart } from '../core/recipes-ui.js';
import { setQuery } from '../core/router.js';
import { openPanel } from '../shell.js';

const FORM = new Set(['squat', 'lunge', 'plank', 'press', 'tree', 'warrior2', 'mountain', 'armraise', 'sidebend']);
const muscle = m => t(m[0].toUpperCase() + m.slice(1));
const kit = e => (e.equipment.length ? e.equipment.map(x => cat('equipment', x)).join(', ') : t('No equipment'));
const favourite = (e, onChange) => heart(e, onChange, { path: `/exercises/${e.slug}`, name: t(e.name) });

const card = (e, onHeart) => html`<article class="card move-card" data-a=${areaOf(e)}><a href=${`/app/workouts/${e.slug}`}>${thumb(e)}<h3>${t(e.name)}</h3></a><p class="small muted">${cat('areas', e.areas[0])} · ${kit(e)}</p><div class="chips"><span class="tag" data-a="ai">${t(LEVEL[e.level])}</span><span class="tag">${muscle(e.muscles[0])}</span></div>${favourite(e, onHeart)}${e.done_days ? html`<span class="done-mark" title=${t('Completed')}>${icon('check', t('Completed'))}</span>` : ''}</article>`;

/** One line of cards that slides sideways: by touch, by keyboard, or with the two arrows. */
function strip(title, cards, action) {
  const row = html`<div class="strip">${cards}</div>`;
  const slide = way => () => row.scrollBy({ left: way * row.clientWidth * .85, behavior: 'smooth' });
  const arrows = html`<span class="row nowrap strip-nav" style="--g:2px"><button class="icon-btn s" aria-label=${t('Show earlier ones')} onclick=${slide(-1)}>${icon('left')}</button><button class="icon-btn s" aria-label=${t('Show more')} onclick=${slide(1)}>${icon('right')}</button></span>`;
  new ResizeObserver(() => { arrows.hidden = row.scrollWidth <= row.clientWidth + 4; }).observe(row);
  return html`<section class="strip-sec"><header class="row between"><h2>${title}</h2><span class="row" style="--g:6px">${action ?? ''}${arrows}</span></header>${row}</section>`;
}

export default async function workouts({ query }) {
  const KEYS = ['q', 'area', 'level', 'equipment', 'muscle', 'place', 'kind', 'favourite', 'completed', 'video'];
  const f = Object.fromEntries(KEYS.map(k => [k, query.get(k) ?? '']));
  let shelf = await get('/exercises/library').catch(() => null); // the list below explains it if we are offline
  const filtered = () => KEYS.some(k => f[k]);
  const change = () => { setQuery(f); results.update(); quick.update(); };
  const set = (key, value) => { f[key] = value; change(); page.update(); };
  const clear = () => { KEYS.forEach(k => { f[k] = ''; }); change(); page.update(); };
  const onHeart = async e => { if (shelf) shelf.favourites += e.favourite ? 1 : -1; quick.update(); if (f.favourite) results.update(); };
  const count = (group, id) => { const n = shelf?.[group].find(x => x.id === id)?.count; return n == null ? '' : ` (${num(n)})`; };

  const rows = list => cats('areas').map(a => [a, list.filter(e => e.areas[0] === a)]).filter(([, items]) => items.length).map(([a, items]) => html`<div data-a=${AREA[a]}>${strip(cat('areas', a), items.map(e => card(e, onHeart)), html`<button class="link" aria-label=${`${t('See all')}: ${cat('areas', a)}`} onclick=${() => { set('area', a); scrollTo({ top: 0, behavior: 'smooth' }); }}>${t('See all')}${count('areas', a)}</button>`)}</div>`);
  const results = live(() => load(() => get(`/exercises?${new URLSearchParams(Object.entries(f).filter(([, v]) => v))}`), list => {
    if (!filtered()) return html`<div class="stack" style="--g:26px">${shelf?.recent.length ? strip(t('Recently viewed'), shelf.recent.map(e => card(e, onHeart))) : ''}${rows(list)}</div>`;
    if (list.length) return html`<div class="stack"><div class="row between"><p class="on-page" role="status">${plural(list.length, '{n} workout', '{n} workouts')}</p><button class="link" onclick=${clear}>${t('Clear filters')}</button></div><div class="grid" style="--min:200px">${list.map(e => card(e, onHeart))}</div></div>`;
    const only = KEYS.filter(k => f[k]);
    const first = only.length === 1 && { favourite: [t('No favourites yet'), t('Tap the heart on a workout to keep it here.')], completed: [t('Nothing completed yet'), t('Open a workout and mark it as completed when you finish.')], video: [t('No videos yet'), t('Workouts appear here as soon as their 3D video is added.')] }[only[0]];
    return empty({ title: first ? first[0] : t('No workout matches'), text: first ? first[1] : t('Try fewer filters or another word.'), action: html`<button class="btn" onclick=${clear}>${first ? t('Show all workouts') : t('Clear filters')}</button>` });
  }));
  const select = (key, label, any, options) => html`<select aria-label=${label} data-f=${key} class=${f[key] ? 'on' : ''} onchange=${e => { f[key] = e.target.value; e.target.classList.toggle('on', !!f[key]); change(); }}>${[['', any], ...options].map(([k, text]) => html`<option value=${k} selected=${String(k) === f[key]}>${text}</option>`)}</select>`;
  const quick = live(() => choices({ multi: true, value: ['favourite', 'completed', 'video'].filter(k => f[k]), options: [['favourite', `${t('Favourites')}${shelf ? ` (${num(shelf.favourites)})` : ''}`, 'heart'], ['completed', `${t('Completed')}${shelf ? ` (${num(shelf.completed)})` : ''}`, 'check'], ['video', `${t('With video')}${shelf ? ` (${num(shelf.videos)})` : ''}`, 'video']], onChange: v => { for (const k of ['favourite', 'completed', 'video']) f[k] = v.includes(k) ? 'true' : ''; change(); } }));
  const areas = () => { const c = choices({ options: [['', t('All')], ...cats('areas').map(k => [k, `${cat('areas', k)}${count('areas', k)}`])], value: f.area, onChange: v => { f.area = v; change(); } }); c.classList.add('scroll'); queueMicrotask(() => { const on = c.querySelector('[aria-pressed=true]'); if (on?.offsetLeft) c.scrollLeft = on.offsetLeft - 60; }); return c; };
  const equipment = ['none', ...cats('equipment')].filter(k => !shelf || shelf.equipment.some(x => x.id === k)), muscles = cats('muscles').filter(k => !shelf || shelf.muscles.some(x => x.id === k));
  const page = live(() => html`<div class="stack" style="--g:16px">${head({ title: t('Workout Library'), text: t('Find a workout by muscle, level or equipment, and learn it step by step.') })}
    <div class="searchbar"><span aria-hidden="true">${icon('search')}</span><input type="search" value=${f.q} aria-label=${t('Search workouts')} placeholder=${t('Search by name or muscle')} oninput=${debounce(e => { f.q = e.target.value.trim(); change(); }, 300)}></div>
    <div data-a="move" role="group" aria-label=${t('Category')}>${areas()}</div>
    <div class="filters">${select('level', t('Difficulty'), t('Any difficulty'), Object.entries(LEVEL).map(([k, l]) => [k, t(l)]))}${select('muscle', t('Muscle group'), t('Any muscle'), muscles.map(k => [k, cat('muscles', k)]))}${select('equipment', t('Equipment'), t('Any equipment'), equipment.map(k => [k, k === 'none' ? t('No equipment') : cat('equipment', k)]))}${select('place', t('Place'), t('Any place'), cats('places').map(k => [k, cat('places', k)]))}${select('kind', t('Type'), t('Any type'), cats('kinds').map(k => [k, cat('kinds', k)]))}</div>
    <div class="quick" data-a="wellness">${quick}</div>${results}</div>`);
  return page;
}

/** "Mark as completed", once a day. It also works offline and is sent later. */
function completion(e) {
  const change = on => ev => act(ev, async () => {
    const r = await save('PUT', `/exercises/${e.slug}/completed`, { on, day: state.me.today }, `${t('Completed')}: ${t(e.name)}`);
    if ('done_days' in r) Object.assign(e, r); else Object.assign(e, { done_today: on, done_days: Math.max(0, e.done_days + (on ? 1 : -1)) });
    if (!on && e.done_today) e.done_in_plan = true;
    box.update();
    saved(r, on ? t('Completed. Well done!') : t('Removed from today'));
  });
  const box = live(() => html`${e.done_today ? html`<div class="done-today" data-a="move">${petal('check', { a: 'move', size: 42 })}<span class="grow"><b>${t('Completed today')}</b>${e.done_in_plan ? html`<br><span class="small">${t('You ticked it in your plan.')}</span>` : ''}</span>${e.done_in_plan ? '' : html`<button class="link" data-f="undo" onclick=${change(false)}>${t('Undo')}</button>`}</div>` : html`<button class="btn primary wide" data-f="done" onclick=${change(true)}>${icon('check')}${t('Mark as completed')}</button>`}${e.done_days ? html`<p class="small muted">${plural(e.done_days, 'Completed on {n} day so far', 'Completed on {n} days so far')}${!e.done_today && e.last_done ? ` · ${t('last on {date}', { date: day(e.last_done) })}` : ''}</p>` : ''}`, 'div', 'stack completion');
  return box;
}

export async function detail({ params }) {
  const e = await get(`/exercises/${encodeURIComponent(params.slug)}`), a = areaOf(e), [main, ...others] = e.muscles;
  const fact = (ico, label, value) => html`<div>${petal(ico, { a, soft: true, size: 40 })}<div><dt class="small muted">${label}</dt><dd>${value}</dd></div></div>`;
  return html`<div class="stack" style="--g:18px"><a class="link" href="/app/workouts">${t('Back to the library')}</a>
    <div class="workout"><div class="workout-side"><div class="workout-video">${player(e)}${e.video?.credit ? html`<p class="small muted credit">${t('Video by {name}', { name: e.video.credit })}</p>` : ''}</div>
      <section class="card drawing" data-a=${a}><h3>${t('Movement drawing')}</h3>${figure(e.slug, { label: t('Animated drawing of {name}', { name: t(e.name) }) })}</section></div>
    <div class="workout-main">
      <section class="card stack about" data-a=${a}><div class="row nowrap top"><div class="grow">${head({ title: t(e.name), text: `${t(e.name) === e.name ? '' : `${e.name} · `}${e.areas.map(x => cat('areas', x)).join(', ')}` })}</div>${favourite(e)}</div>
        <dl class="facts-row">${fact('chart', t('Difficulty'), t(LEVEL[e.level]))}${fact('clock', t('Duration'), t('About {time}', { time: duration(e.minutes) }))}${fact('refresh', t('Suggested'), dose({ amount: e.dose, sets: e.sets, exercise: e }))}${fact('dumbbell', t('Equipment'), kit(e))}</dl>
        <div><h3 style="margin-bottom:8px">${t('Target muscles')}</h3><div class="chips"><span class="tag main-muscle">${icon('bolt')}${muscle(main)}</span>${others.map(m => html`<span class="tag">${muscle(m)}</span>`)}</div></div>
        ${completion(e)}</section>
      <section class="card">${guide(e, { big: false })}</section></div></div>
    <div class="grid fit" style="--min:min(100%,280px)">
      ${FORM.has(e.form_rule) ? html`<a class="card tint row nowrap" data-a="ai" style="text-decoration:none;color:inherit" href=${`/app/form?movement=${e.form_rule}`}>${petal('pose', { a: 'ai', size: 48 })}<span><b>${t('Check my form')}</b><br><span class="small">${t('Uses your camera on this device. Nothing is recorded.')}</span></span></a>` : ''}
      <button class="card tint row nowrap" data-a="ai" style="text-align:start" onclick=${() => openPanel(t('How do I do {name} safely?', { name: t(e.name) }))}>${petal('chat', { a: 'ai', size: 48 })}<span><b>${t('Ask about this')}</b><br><span class="small">${t('Your companion can explain or adapt it.')}</span></span></button>
      <section class="card" data-a="nutrition"><h3 style="margin-bottom:10px">${t('Good places')}</h3><div class="chips">${e.places.map(p => html`<span class="tag">${cat('places', p)}</span>`)}</div></section></div>
    ${e.similar.length ? strip(t('Similar movements'), e.similar.map(o => card(o))) : ''}</div>`;
}
