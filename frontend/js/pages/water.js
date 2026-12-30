import { html, live } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { t, volume } from '../core/i18n.js';
import { get, save } from '../core/api.js';
import { state, patchProfile } from '../core/store.js';
import { act, card, choices, field, head, modal, saved, stepper, toast } from '../core/ui.js';
import { chart, series } from '../core/charts.js';
import { waterVessel } from '../core/water-gl.js';
import { refreshReminders } from '../core/reminders.js';

export default async function water() {
  let d = await get('/water');
  const full = () => Math.max(d.goal ?? 0, 2000, d.week.reduce((m, w) => Math.max(m, w.ml), 0) * (d.goal ? 0 : 1)), vessel = waterVessel(Math.min(1, d.total / full()));
  const reload = async () => { d = await get('/water'); redraw(); refreshReminders(); };
  const redraw = () => { vessel.set(Math.min(1, d.total / full())); page.update(); };
  const add = (e, ml) => act(e, async () => {
    const r = await save('POST', '/water', { ml }, t('{n} of water', { n: volume(ml) }));
    if (r.pending) { d.total += ml; d.week.at(-1).ml += ml; d.items.push({ ml, logged_at: new Date().toISOString(), waiting: true }); redraw(); saved(r); } else await reload();
  });
  const time = iso => new Intl.DateTimeFormat([], { hour: 'numeric', minute: '2-digit', timeZone: state.me.profile.timezone }).format(new Date(iso));
  function other(entry) {
    let ml = entry?.ml ?? 300;
    modal({ title: entry ? t('Change this entry') : t('Another amount'), a: 'wellness', body: html`<div class="center">${stepper({ value: ml, min: 10, max: 3000, step: 50, show: v => `${volume(v)}`, onChange: v => { ml = v; }, label: t('Amount') })}</div>`, footer: close => [html`<button class="btn primary" onclick=${e => act(e, async () => { if (entry) { const r = await save('PATCH', `/water/${entry.id}`, { ml }, t('{n} of water', { n: volume(ml) })); if (r.pending) saved(r); else await reload(); } else await add(null, ml); close(); })}>${entry ? t('Save') : t('Add')}</button>`] });
  }
  function settings() {
    const p = state.me.profile, v = { water_goal_ml: p.water_goal_ml, glass_ml: p.glass_ml, water_every_minutes: p.water_every_minutes };
    const goal = live(() => html`<div class="stack">${choices({ options: [[false, t('No goal')], [true, t('Set a goal')]], value: v.water_goal_ml != null, onChange: on => { v.water_goal_ml = on ? (state.me.age < 14 ? 1500 : 2000) : null; goal.update(); } })}${v.water_goal_ml == null ? '' : stepper({ value: v.water_goal_ml, min: 250, max: 6000, step: 250, show: x => `${volume(x)}`, onChange: x => { v.water_goal_ml = x; }, label: t('Daily goal') })}</div>`);
    modal({ title: t('Water settings'), a: 'wellness', body: html`<div class="stack" style="--g:22px"><div class="field"><span class="label">${t('Daily goal')}</span><span class="hint">${t('Your own choice. European guidance is about {a} to {b} a day from drinks and food together. Heat and exercise raise it.', state.me.age < 14 ? { a: volume(1900), b: volume(2100) } : { a: volume(2000), b: volume(2500) })}</span>${goal}</div><div class="field"><span class="label">${t('My usual glass')}</span>${stepper({ value: v.glass_ml, min: 50, max: 1500, step: 50, show: x => `${volume(x)}`, onChange: x => { v.glass_ml = x; }, label: t('My usual glass') })}</div>${field({ label: t('Remind me to drink'), name: 'every', options: [[0, t('Never')], [60, t('Every hour')], [90, t('Every 1½ hours')], [120, t('Every 2 hours')], [180, t('Every 3 hours')]], value: v.water_every_minutes, hint: t('Between 8 am and 9 pm, if you have not logged water.'), onchange: e => { v.water_every_minutes = +e.target.value; } })}</div>`,
      footer: close => [html`<button class="btn primary" onclick=${e => act(e, async () => { await patchProfile(v); close(); await reload(); toast(t('Saved')); })}>${t('Save')}</button>`] });
  }
  const page = live(() => html`<div class="stack" style="--g:18px" data-a="wellness">${head({ title: t('Water Tracker'), text: t('Sip, tap, done.'), actions: html`<button class="btn" onclick=${settings}>${icon('gear')}${t('Water settings')}</button>` })}
    <div class="split"><section class="card water-main"><div class="vessel-slot">${vessel}</div><div class="stack" style="--g:14px"><p><span class="huge num">${volume(d.total)}</span> <span class="lead">${d.goal ? t('of {b}', { b: volume(d.goal) }) : t('today')}</span></p><p class="muted">${d.goal ? (d.total >= d.goal ? t('Goal reached. Lovely.') : t('{n} to go', { n: volume(d.goal - d.total) })) : t('No goal set. Just keep count.')}</p>
      <button class="btn primary big" onclick=${e => add(e, d.glass)}>${icon('plus')}${t('A glass, {n}', { n: volume(d.glass) })}</button><div class="row">${[150, 500, 750].filter(m => m !== d.glass).map(m => html`<button class="btn s" onclick=${e => add(e, m)}>${volume(m)}</button>`)}<button class="btn s quiet" onclick=${() => other()}>${t('Other')}</button></div></div></section>
      ${card(t('Today’s sips'), d.items.length ? html`<ul class="list">${[...d.items].reverse().map(i => html`<li>${icon('drop')}<b class="num">${volume(i.ml)}</b><span class="muted small grow">${time(i.logged_at)}${i.waiting ? ` · ${t('Waiting')}` : ''}</span>${i.id ? [html`<button class="icon-btn s" aria-label=${t('Change')} onclick=${() => other(i)}>${icon('edit')}</button>`, html`<button class="icon-btn s" aria-label=${t('Remove')} onclick=${e => act(e, async () => { const r = await save('DELETE', `/water/${i.id}`, null, t('Remove {n} of water', { n: volume(i.ml) })); if (r.pending) saved(r); else await reload(); })}>${icon('trash')}</button>`] : ''}</li>`)}</ul>` : html`<p class="muted">${t('Your first glass will show here.')}</p>`)}</div>
    ${card(t('This week'), chart({ title: t('Water'), points: series(d.week, w => w.ml), unit: v => `${volume(v)}`, goal: d.goal, goalLabel: d.goal ? t('Goal {n}', { n: volume(d.goal) }) : '', height: 210 }))}</div>`);
  return page;
}
