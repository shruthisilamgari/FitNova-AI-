import { html, live, mount } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { figure } from '../core/figure.js';
import { t, num, day, duration, addDays } from '../core/i18n.js';
import { get, save, send } from '../core/api.js';
import { state, cat } from '../core/store.js';
import { act, choices, confirm, field, head, load, modal, saved, stepper, toast, meter, empty } from '../core/ui.js';
import { dose, openGuide, KIND_AREA } from '../core/exercise.js';
import { chime, buzz } from '../core/reminders.js';

const PARTS = [['warmup', 'Warm up'], ['main', 'Main part'], ['cooldown', 'Cool down']];
const EFFORT = [[1, 'Very easy'], [2, 'Easy'], [3, 'Just right'], [4, 'Hard'], [5, 'Too hard']];

export default async function session({ params, onLeave }) {
  let s = await get(`/workouts/${params.id}`);
  const set = next => { s = next; page.update(); };
  async function tick(i, done) {
    i.done = done; page.update();
    const r = await save('PATCH', `/workout-items/${i.id}`, { done }, `${t(s.title)}: ${t(i.exercise.name)}`);
    if (r.pending) saved(r); else if (r.items) set(r);
  }
  async function status(value, extra = {}) {
    const r = await save('PATCH', `/workouts/${s.id}`, { status: value, ...extra }, t(s.title));
    if (r.pending) { s.status = value; page.update(); saved(r); } else set(r.items ? r : await get(`/workouts/${s.id}`));
  }
  function finish() {
    let effort = s.effort ?? 3, minutes = s.minutes_done ?? s.minutes, note = s.note;
    modal({ title: t('How did it feel?'), a: 'move', body: html`<div class="stack" style="--g:20px">${choices({ options: EFFORT.map(([n, l]) => [n, t(l)]), value: effort, onChange: v => { effort = v; } })}
      <div class="field"><span class="label">${t('Minutes you moved')}</span>${stepper({ value: minutes, min: 1, max: 600, step: 1, onChange: v => { minutes = v; }, label: t('Minutes you moved') })}</div>
      ${field({ label: t('Notes for yourself (optional)'), name: 'note', area: true, maxlength: 500, value: note, oninput: e => { note = e.target.value; } })}<p class="small muted">${t('Your answer shapes next week’s suggestions.')}</p></div>`,
    footer: close => [html`<button class="btn primary" onclick=${e => act(e, async () => { await status('done', { effort, minutes_done: minutes, note }); close(); toast(t('Workout finished. Nicely done.'), { ico: 'star' }); })}>${icon('check')}${t('Finish workout')}</button>`] });
  }
  function reschedule() {
    const f = field({ label: t('New day'), name: 'day', type: 'date', value: s.day, min: state.me.today, max: addDays(state.me.today, 60) });
    modal({ title: t('Move this workout'), a: 'move', body: f, footer: close => [html`<button class="btn primary" onclick=${e => act(e, async () => { set(await send('PATCH', `/workouts/${s.id}`, { day: f.querySelector('input').value })); close(); toast(t('Moved to {day}.', { day: day(s.day) })); })}>${t('Move')}</button>`] });
  }
  function edit(i) {
    let sets = i.sets, amount = i.amount;
    const m = modal({ title: t(i.exercise.name), a: 'move', body: html`<div class="stack" style="--g:20px"><div class="row" style="--g:28px"><div class="field"><span class="label">${t('Sets')}</span>${stepper({ value: sets, min: 1, max: 8, onChange: v => { sets = v; }, label: t('Sets') })}</div><div class="field"><span class="label">${{ secs: t('Seconds'), breaths: t('Breaths'), mins: t('Minutes') }[i.exercise.measure] ?? t('Repetitions')}</span>${stepper({ value: amount, min: 1, max: 600, step: i.exercise.measure === 'secs' ? 5 : 1, onChange: v => { amount = v; }, label: t('Amount') })}</div></div>
      <section><h3 style="margin-bottom:8px">${t('Swap for something similar')}</h3>${load(() => get(`/workout-items/${i.id}/options`), options => (options.length ? html`<ul class="list">${options.map(o => html`<li><div style="width:78px" data-a=${KIND_AREA[o.kind]}>${figure(o.slug, { play: 'hover' })}</div><div class="grow"><b>${t(o.name)}</b><br><span class="small muted">${t(o.summary)}</span></div><button class="btn s" onclick=${e => act(e, async () => { const no = m.body.querySelector('[name=avoid]').checked; set(await send('POST', `/workout-items/${i.id}/swap`, { slug: o.slug, avoid_old: no })); m.close(); toast(t('Swapped.')); })}>${t('Choose')}</button></li>`)}</ul>` : empty({ title: t('No similar movement fits your place and equipment.') })), 1)}
      <label class="check" style="margin-top:8px"><input type="checkbox" name="avoid"><span>${t('Leave this one out of future plans')}</span></label></section></div>`,
    footer: close => [html`<button class="btn quiet danger" onclick=${e => act(e, async () => { set(await send('DELETE', `/workout-items/${i.id}`)); close(); })}>${icon('trash')}${t('Remove')}</button>`, html`<button class="btn primary" onclick=${e => act(e, async () => { set(await send('PATCH', `/workout-items/${i.id}`, { sets, amount })); close(); })}>${t('Save')}</button>`] });
  }
  function add() {
    const box = html`<div></div>`;
    const find = async q => mount(box, load(() => get(`/exercises?place=${s.place}&q=${encodeURIComponent(q)}`), rows => html`<ul class="list">${rows.slice(0, 30).map(o => html`<li><div style="width:70px" data-a=${KIND_AREA[o.kind]}>${figure(o.slug, { play: 'hover' })}</div><div class="grow"><b>${t(o.name)}</b><br><span class="small muted">${cat('kinds', o.kind)}</span></div><button class="btn s" onclick=${e => act(e, async () => { set(await send('POST', `/workouts/${s.id}/items`, { slug: o.slug })); m.close(); })}>${icon('plus')}${t('Add')}</button></li>`)}</ul>`));
    const m = modal({ title: t('Add a movement'), a: 'move', body: html`<div class="stack"><input type="search" aria-label=${t('Search')} placeholder=${t('Search exercises')} onchange=${e => find(e.target.value)}>${box}</div>` });
    find('');
  }

  /* ---- guided mode: one movement at a time, with a timer and a breathing cue ---- */
  function guided() {
    const queue = s.items.flatMap(i => (i.done ? [] : Array.from({ length: i.sets }, (_, n) => ({ i, set: n + 1 }))));
    if (!queue.length) { finish(); return; }
    let at = 0, left = 0, total = 0, timer = 0, paused = false, lock = null;
    navigator.wakeLock?.request('screen').then(l => { lock = l; }).catch(() => {});
    const SECS = { secs: 1, mins: 60, breaths: 6 };
    const load1 = () => { const { i } = queue[at]; total = left = SECS[i.exercise.measure] ? i.amount * SECS[i.exercise.measure] : 0; paused = total > 0; };
    const cue = () => { const e = queue[at].i.exercise; const calm = ['breaths'].includes(e.measure) || ['breathing', 'meditation', 'yoga'].includes(e.kind); if (!calm || !total || paused) return ''; return (total - left) % 8 < 4 ? t('Breathe in') : t('Breathe out'); };
    const box = live(() => {
      const { i, set: n } = queue[at], e = i.exercise, mm = Math.floor(left / 60), ss = String(left % 60).padStart(2, '0');
      return html`<div class="guided" data-a=${KIND_AREA[e.kind]}><div class="row between"><span class="tag">${t(PARTS.find(p => p[0] === i.part)[1])}</span><span class="num muted">${num(at + 1)} / ${num(queue.length)}</span></div>${meter(at / queue.length, t('{a} of {b} done', { a: num(at), b: num(queue.length) }))}
        <div class="guided-fig"></div><h2 class="center" style="font-size:1.7rem">${t(e.name)}</h2><p class="center lead">${dose({ ...i, sets: 1 })}${i.sets > 1 ? ` · ${t('Set {n} of {total}', { n: num(n), total: num(i.sets) })}` : ''}</p>
        ${total ? html`<p class="center timer num" role="timer">${mm}:${ss}</p><p class="center strong" aria-live="polite" style="min-height:1.6em">${cue()}</p>` : html`<p class="center muted">${t('Move at your own pace, then tap Done.')}</p>`}
        <div class="row" style="justify-content:center">${total ? html`<button class="btn" data-f="pp" onclick=${() => { paused = !paused; box.update2(); }}>${icon(paused ? 'play' : 'pause')}${paused ? t('Start timer') : t('Pause')}</button>` : ''}<button class="btn primary" data-f="dn" onclick=${next}>${icon('check')}${t('Done')}</button><button class="btn quiet" data-f="sk" onclick=${() => step(false)}>${t('Skip')}</button></div><p class="center"><button class="link" onclick=${() => openGuide(e.slug, t(e.name))}>${t('How to do this')}</button></p></div>`;
    });
    let fig;
    box.update2 = () => { box.update(); box.querySelector('.guided-fig').append(fig); };
    const fresh = () => { load1(); fig = figure(queue[at].i.exercise.slug); box.update2(); };
    async function next() { const { i, set: n } = queue[at]; if (n === i.sets) await tick(i, true).catch(() => {}); step(true); }
    function step(done) {
      if (done) buzz();
      const item = queue[at].i;
      at += 1;
      if (!done) while (at < queue.length && queue[at].i === item) at += 1;
      if (at >= queue.length) { m.close(); finish(); return; }
      fresh();
    }
    const m = modal({ title: t(s.title), wide: true, a: 'move', body: box, onClose: () => { clearInterval(timer); lock?.release?.(); } });
    fresh();
    timer = setInterval(() => {
      if (paused || !total) return;
      left = Math.max(0, left - 1);
      if (!left) { paused = true; if (state.me.profile.notify_sound) chime(); buzz(); }
      box.update2();
    }, 1000);
    onLeave(() => m.close());
  }

  const row = i => html`<li class=${`move ${i.done ? 'done' : ''}`} data-a=${KIND_AREA[i.exercise.kind]}><button class="tickbox" role="checkbox" aria-checked=${String(i.done)} aria-label=${t('Mark {name} done', { name: t(i.exercise.name) })} data-f=${`tick-${i.id}`} onclick=${() => act(null, () => tick(i, !i.done))}>${i.done ? icon('check') : ''}</button>
    <button class="move-main" onclick=${() => openGuide(i.exercise.slug, t(i.exercise.name))}><span class="move-fig">${figure(i.exercise.slug, { play: 'hover' })}</span><span class="grow"><b>${t(i.exercise.name)}</b><br><span class="small muted">${dose(i)}</span></span></button>
    ${s.status === 'planned' ? html`<button class="icon-btn" aria-label=${t('Change {name}', { name: t(i.exercise.name) })} onclick=${() => edit(i)}>${icon('swap')}</button>` : ''}</li>`;
  const page = live(() => html`<div class="stack" style="--g:18px"><a class="link" href="/app/fitness">${t('Back to the week')}</a>${head({ title: t(s.title), text: `${day(s.day, { weekday: 'long', day: 'numeric', month: 'long' })} · ${duration(s.minutes)} · ${cat('places', s.place)}`,
    actions: s.status === 'planned' ? [html`<button class="btn" onclick=${reschedule}>${icon('calendar')}${t('Move')}</button>`, html`<button class="btn primary" onclick=${guided} disabled=${s.day > state.me.today}>${icon('play')}${t('Guide me through it')}</button>`] : html`<button class="btn" onclick=${e => act(e, () => status('planned'))}>${icon('refresh')}${t('Open again')}</button>` })}
    ${s.status === 'done' ? html`<div class="card tint row" data-a="move">${icon('check')}<div class="grow"><b>${t('Finished')}</b> · ${duration(s.minutes_done ?? s.minutes)}${s.effort ? ` · ${t(EFFORT[s.effort - 1][1])}` : ''}${s.note ? html`<br>${s.note}` : ''}</div><button class="btn s" onclick=${finish}>${t('Edit')}</button></div>` : s.status === 'skipped' ? html`<div class="card tint" data-a="main">${t('You skipped this one. That is fine.')}</div>` : meter(s.done_count / Math.max(1, s.count), t('{a} of {b} done', { a: num(s.done_count), b: num(s.count) }))}
    ${PARTS.map(([k, l]) => { const items = s.items.filter(i => i.part === k); return items.length ? html`<section class="card"><header><h2>${t(l)}</h2><span class="muted small">${num(items.length)}</span></header><ul class="moves">${items.map(row)}</ul></section>` : ''; })}
    ${s.status === 'planned' ? html`<div class="row"><button class="btn" onclick=${add}>${icon('plus')}${t('Add a movement')}</button><button class="btn quiet end" onclick=${async e => { if (await confirm({ title: t('Skip this workout?'), text: t('It stays in your history as skipped. You can open it again.'), action: t('Skip it') })) act(e, () => status('skipped')); }}>${t('Skip this workout')}</button><button class="btn primary" disabled=${s.day > state.me.today} onclick=${finish}>${icon('check')}${t('Finish workout')}</button></div>${s.day > state.me.today ? html`<p class="small on-page">${t('This workout is planned for a later day. Move it to today to start now.')}</p>` : ''}` : ''}</div>`);
  return page;
}
