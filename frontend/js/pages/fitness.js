import { html, live } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { figure } from '../core/figure.js';
import { t, num, day, addDays, duration, plural } from '../core/i18n.js';
import { get, send } from '../core/api.js';
import { state, cat, patchProfile } from '../core/store.js';
import { act, card, confirm, head, meter, modal, notice, saved, toast, empty } from '../core/ui.js';
import { pieces } from '../core/prefs.js';
import { focusArt } from './dashboard.js';

const TONE = { strength: 'main', cardio: 'challenge', yoga: 'ai', mobility: 'move', mind: 'wellness', outdoor: 'move', dance: 'wellness' };
export default async function fitness({ query }) {
  const me = state.me;
  let start = query.get('week') || me.week_start, data = await get(`/workouts?start=${start}`);
  const reload = async () => { data = await get(`/workouts?start=${start}`); page.update(); };
  const move = async (e, by) => act(e, async () => { start = addDays(start, by); await reload(); });

  const path = () => {
    const p = data.programme;
    if (!p) return '';
    return card('', html`<div class="stack"><div class="row between"><div><h2>${p.finished ? t('Programme complete') : t('Week {n} of {total}', { n: num(p.week), total: num(p.weeks) })}</h2><p class="muted">${p.finished ? t('Well done. Start a new one from “Change my plan”.') : `${t(p.phase_name)}. ${t(p.phase_note)}`}</p></div>${p.easy_week ? html`<span class="tag" data-a="nutrition">${icon('leaf')}${t('Easier week')}</span>` : ''}</div>
      <ol class="phases">${p.phases.map((f, i) => { const span = f.to - f.from + 1, got = Math.max(0, Math.min(span, p.week - f.from + (p.finished ? 1 : 0))); return html`<li style=${`flex:${span}`} class=${i === p.phase ? 'now' : ''}>${meter(got / span, t('{a} of {b} weeks', { a: num(got), b: num(span) }))}<b>${t(f.name)}</b><span class="small muted">${t('Weeks {a} to {b}', { a: num(f.from), b: num(f.to) })}</span></li>`; })}</ol>
      <p class="small muted">${t('Exercise amounts grow only after weeks you completed comfortably, and every few weeks are lighter on purpose.')}</p></div>`, { a: 'move' });
  };
  const week = () => {
    const by = Object.groupBy(data.sessions, s => s.day);
    const end = data.programme?.end;
    return html`<ul class="week">${Array.from({ length: 7 }, (_, i) => addDays(start, i)).map(d => {
      const list = by[d] ?? [];
      return html`<li class=${d === me.today ? 'today-col' : ''}><header><b>${day(d, { weekday: 'long' })}</b><span class="small muted">${d === me.today ? t('Today') : day(d, { day: 'numeric', month: 'short' })}</span></header>
        ${list.length ? list.map(s => html`<a class=${`session ${s.status}`} data-a=${TONE[s.focus] ?? 'move'} href=${`/app/fitness/${s.id}`}><div class="session-art">${figure(focusArt(s.focus), { play: 'hover' })}</div><div class="grow"><b>${t(s.title)}</b><br><span class="small">${duration(s.minutes)} · ${cat('places', s.place)}</span><br>${s.status === 'done' ? html`<span class="tag" data-a="move">${icon('check')}${t('Done')}</span>` : s.status === 'skipped' ? html`<span class="tag" data-a="main">${t('Skipped')}</span>` : s.done_count ? html`<span class="tag">${t('{a} of {b} done', { a: num(s.done_count), b: num(s.count) })}</span>` : html`<span class="small muted">${plural(s.count, '{n} movement', '{n} movements')}</span>`}</div></a>`)
          : html`<p class="rest small muted">${end && d > end ? t('After your programme') : t('Rest day')}</p>`}</li>`;
    })}</ul>`;
  };
  async function rebuild(e) {
    if (!(await confirm({ title: t('Build this week again?'), text: t('Finished and skipped workouts stay. Other workouts from today onward are replaced.'), action: t('Build again'), a: 'move' }))) return;
    await act(e, async () => { data = await send('POST', '/workouts/generate', { start }); page.update(); toast(t('Your week is ready.')); });
  }
  function change() {
    const v = { ...me.profile }, set = (k, x) => { v[k] = x; };
    const p = pieces(v, set), keys = ['environments', 'home_styles', 'goals', 'level', 'days', 'minutes', 'intensity', 'equipment', 'activities', 'programme_months'];
    modal({ title: t('Change my plan'), wide: true, a: 'move', body: html`<div class="stack" style="--g:24px">${[p.places, p.homeStyles, p.goals, p.level, p.days, p.minutes, p.intensity, p.equipment, p.activities, p.programme].map(f => f())}</div>`,
      footer: close => [html`<button class="btn quiet" onclick=${close}>${t('Cancel')}</button>`, html`<button class="btn primary" onclick=${e => act(e, async () => {
        if (!v.environments.length || !v.days.length) { toast(t('Please choose at least one place and one day.'), { ico: 'alert' }); return; }
        await patchProfile(Object.fromEntries(keys.map(k => [k, v[k]])), { replan: true });
        close(); await reload(); saved(null, t('Your plan is updated.'));
      })}>${t('Save and rebuild')}</button>`] });
  }
  const page = live(() => html`<div class="stack" style="--g:18px">${head({ title: t('AI Fitness Planner'), text: t('Made from your goals, time, places and equipment. It adapts only when you agree.'), actions: html`<button class="btn" onclick=${change}>${icon('edit')}${t('Change my plan')}</button>` })}
    ${path()}<div class="row between"><div class="row nowrap"><button class="icon-btn" aria-label=${t('Previous week')} data-f="prev" onclick=${e => move(e, -7)}>${icon('left')}</button><h2 class="num">${day(start, { day: 'numeric', month: 'short' })} – ${day(addDays(start, 6), { day: 'numeric', month: 'short' })}</h2><button class="icon-btn" aria-label=${t('Next week')} data-f="next" onclick=${e => move(e, 7)}>${icon('right')}</button></div>
    <button class="btn s" onclick=${rebuild} disabled=${addDays(start, 6) < me.today}>${icon('refresh')}${t('Rebuild this week')}</button></div>
    ${data.sessions.length ? week() : empty({ title: t('Nothing planned this week'), text: addDays(start, 6) < me.today ? t('There were no workouts in this week.') : t('Build the week to see your workouts.'), action: addDays(start, 6) < me.today ? '' : html`<button class="btn primary" onclick=${e => act(e, async () => { data = await send('POST', '/workouts/generate', { start }); page.update(); })}>${t('Build this week')}</button>` })}
    ${notice(html`${t('Missed something? Open the workout and move it to another day, or skip it. One missed session never undoes your progress.')}`, { ico: 'heart', a: 'wellness', action: html`<a class="link" href="/app/progress?view=weekly">${t('See your weekly review')}</a>` })}</div>`);
  return page;
}
