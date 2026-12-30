import { html, live } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { t, num, day, addDays, duration, plural } from '../core/i18n.js';
import { get, save, send } from '../core/api.js';
import { state, cat, cats, patchProfile } from '../core/store.js';
import { act, card, choices, empty, field, head, modal, petal, saved, stepper, toast, toggle } from '../core/ui.js';
import { chart } from '../core/charts.js';

const SPORT = { badminton: ['bolt', 'challenge'], swimming: ['drop', 'nutrition'], cricket: ['ball', 'main'], basketball: ['ball', 'challenge'], football: ['ball', 'move'], volleyball: ['ball', 'nutrition'], tennis: ['ball', 'move'], 'table-tennis': ['target', 'main'], cycling: ['refresh', 'move'], running: ['shoe', 'main'], walking: ['steps', 'move'], dancing: ['sound', 'wellness'], hiking: ['tree', 'move'], skating: ['shoe', 'ai'], yoga: ['lotus', 'ai'] };
export default async function activity() {
  let d = await get('/activity?days=60');
  const reload = async () => { d = await get('/activity?days=60'); page.update(); };
  function log(sport = 'walking') {
    let minutes = 30, when = state.me.today, note = '';
    modal({ title: t('Log an activity'), a: 'move', body: html`<div class="stack" style="--g:20px"><div class="field"><span class="label">${t('Sport')}</span>${choices({ options: cats('sports').map(k => [k, cat('sports', k)]), value: sport, onChange: v => { sport = v; } })}</div><div class="field"><span class="label">${t('How long?')}</span>${stepper({ value: 30, min: 5, max: 720, step: 5, show: duration, onChange: v => { minutes = v; }, label: t('How long?') })}</div><div class="field"><span class="label">${t('When?')}</span>${choices({ options: [0, 1, 2, 3].map(n => [addDays(state.me.today, -n), n === 0 ? t('Today') : n === 1 ? t('Yesterday') : day(addDays(state.me.today, -n), { weekday: 'long' })]), value: when, onChange: v => { when = v; } })}</div>${field({ label: t('Notes for yourself (optional)'), name: 'note', maxlength: 300, oninput: e => { note = e.target.value; } })}</div>`,
      footer: close => [html`<button class="btn primary" onclick=${e => act(e, async () => { const r = await save('POST', '/activity', { sport, minutes, day: when, note }, `${cat('sports', sport)}, ${duration(minutes)}`); close(); saved(r, t('Logged. Every bit counts.')); if (!r.pending) await reload(); })}>${t('Save')}</button>`] });
  }
  function steps() {
    const f = field({ label: t('Steps today'), name: 'steps', type: 'number', inputmode: 'numeric', min: 0, max: 100000, value: d.steps.find(s => s.day === state.me.today)?.steps ?? '' });
    modal({ title: t('Add my steps'), a: 'move', body: f, footer: close => [html`<button class="btn primary" onclick=${e => act(e, async () => { const n = +f.querySelector('input').value; const r = await save('PUT', '/steps', { steps: n }, t('{n} steps', { n: num(n) })); close(); saved(r); if (!r.pending) await reload(); })}>${t('Save')}</button>`] });
  }
  const week = () => { const by = Object.fromEntries(d.steps.map(s => [s.day, s])); return Array.from({ length: 14 }, (_, i) => addDays(state.me.today, i - 13)).map(x => ({ label: day(x, { day: 'numeric', month: 'short' }), long: `${day(x)}${by[x] ? ` · ${by[x].source === 'manual' ? t('Entered by you') : t('From your device')}` : ''}`, value: by[x]?.steps ?? null })); };
  const page = live(() => html`<div class="stack" style="--g:18px" data-a="move">${head({ title: t('Activity and Sports'), text: t('Games, walks and dancing all count toward your week.'), actions: html`<button class="btn primary" onclick=${() => log()}>${icon('plus')}${t('Log an activity')}</button>` })}
    <section class="sports">${cats('sports').map(k => { const [i, a] = SPORT[k] ?? ['ball', 'move']; return html`<button data-a=${a} onclick=${() => log(k)}>${petal(i, { a, size: 50 })}<span>${cat('sports', k)}</span></button>`; })}</section>
    <div class="split">${card(t('Recent activity'), d.items.length ? html`<ul class="list">${d.items.slice(0, 20).map(i => { const [ic, a] = SPORT[i.sport] ?? ['ball', 'move']; return html`<li>${petal(ic, { a, soft: true, size: 42 })}<div class="grow"><b>${cat('sports', i.sport)}</b> · ${duration(i.minutes)}<br><span class="small muted">${day(i.day)}${i.note ? ` · ${i.note}` : ''}</span></div><button class="icon-btn s" aria-label=${t('Remove {name}', { name: cat('sports', i.sport) })} onclick=${e => act(e, async () => { await send('DELETE', `/activity/${i.id}`); await reload(); toast(t('Removed')); })}>${icon('trash')}</button></li>`; })}</ul>` : empty({ title: t('No activity yet'), text: t('Tap a sport above to log your first one.') }))}
      <aside class="stack">${card(t('Steps'), d.track_steps ? html`<div class="stack">${chart({ title: t('Steps'), points: week(), height: 230 })}<div class="row"><button class="btn s fill" onclick=${steps}>${icon('steps')}${t('Add my steps')}</button><button class="btn s quiet" onclick=${e => act(e, async () => { await patchProfile({ track_steps: false }); await reload(); })}>${t('Turn off')}</button></div></div>` : html`<div class="stack">${toggle(t('Track steps'), false, on => act(null, async () => { await patchProfile({ track_steps: on }); await reload(); }), t('Optional. You can add steps yourself.'))}</div>`)}
        <a class="card tint row nowrap" data-a="nutrition" style="text-decoration:none;color:inherit" href="/app/devices">${petal('watch', { a: 'nutrition', size: 50 })}<span><b>${t('Connected Devices')}</b><br><span class="small">${t('See which watches and health apps can share steps.')}</span></span></a><p class="small on-page">${plural(d.items.length, '{n} activity in the last 60 days', '{n} activities in the last 60 days')}</p></aside></div></div>`);
  return page;
}
