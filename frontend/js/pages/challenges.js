import { html, live } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { t, num, clock, plural } from '../core/i18n.js';
import { get, save, send } from '../core/api.js';
import { act, card, confirm, field, head, modal, petal, saved, toast, askUpgrade } from '../core/ui.js';
import { ring } from '../core/charts.js';
import { bloom } from '../core/bloom.js';

const LOOK = { 'wellness-21': ['heart', 'wellness'], 'wellness-30': ['smile', 'wellness'], 'hydration-30': ['drop', 'nutrition'], 'stretch-daily': ['pose', 'move'], 'yoga-21': ['lotus', 'ai'], 'rainbow-plate': ['leaf', 'move'], 'home-cook': ['bowl', 'main'], 'mindful-14': ['moon', 'ai'], 'walk-move-30': ['steps', 'challenge'] };
const look = slug => LOOK[slug] ?? ['star', 'challenge'];

export default async function challenges() {
  let d = await get('/challenges');
  const reload = async () => { d = await get('/challenges'); page.update(); };
  function party(badge) {
    modal({ title: t('You earned a badge'), a: 'challenge', body: html`<div class="center stack" style="align-items:center"><div style="width:190px">${bloom({ spin: true, animate: true })}</div><h2>${t(badge)}</h2><p>${t('Day by day, you did it.')}</p></div>`, footer: close => [html`<button class="btn primary" onclick=${close}>${t('Lovely')}</button>`] });
  }
  const tick = (e, c) => act(e, async () => {
    const r = await save('PUT', `/enrolments/${c.id}/today`, { done: !c.today_done }, `${t(c.title)}: ${t(c.task)}`);
    if (r.pending) { c.today_done = !c.today_done; c.done += c.today_done ? 1 : -1; page.update(); saved(r); return; }
    await reload();
    if (r.earned) party(r.earned);
  });
  const remind = c => { const f = field({ label: t('Remind me at'), name: 'at', type: 'time', value: c.remind_at ?? '18:00' }); modal({ title: t(c.title), a: 'challenge', body: f, footer: close => [c.remind_at ? html`<button class="btn quiet" onclick=${e => act(e, async () => { await send('PATCH', `/enrolments/${c.id}`, { remind_at: null }); close(); await reload(); })}>${t('No reminder')}</button>` : '', html`<button class="btn primary" onclick=${e => act(e, async () => { await send('PATCH', `/enrolments/${c.id}`, { remind_at: f.querySelector('input').value }); close(); await reload(); toast(t('Saved')); })}>${t('Save')}</button>`] }); };
  const details = c => { const mine = d.mine.some(m => m.slug === c.slug && m.status === 'active'); modal({ title: t(c.title), a: look(c.slug)[1], body: html`<div class="stack"><p class="lead">${t(c.summary)}</p><h3>${t('What the days look like')}</h3><ul class="points">${c.tasks.slice(0, 7).map(x => html`<li>${t(x)}</li>`)}</ul><p class="small muted">${t('A missed day is fine. The badge comes when you have ticked {n} days, however long that takes.', { n: num(c.days) })}</p></div>`, footer: close => (mine ? '' : [html`<button class="btn primary" onclick=${e => { if (c.premium && !d.premium) { close(); askUpgrade({ plan: 'premium', message: 'This is part of the Premium plan.' }); return; } act(e, async () => { await send('POST', `/challenges/${c.slug}/join`); close(); await reload(); toast(t('You are in. Today is day one.'), { ico: 'star' }); scrollTo({ top: 0, behavior: 'smooth' }); }); }}>${t('Join')}</button>`]) }); };
  const active = c => { const [ico, a] = look(c.slug); return html`<article class="card mission" data-a=${a}><div class="row nowrap top" style="--g:18px">${ring(c.done / c.days, html`<b class="big-num">${num(c.done)}</b><span class="small">/ ${num(c.days)}</span>`, t('{a} of {b} days', { a: num(c.done), b: num(c.days) }))}<div class="grow"><h2>${t(c.title)}</h2><p class="small muted">${t('Day {n}', { n: num(c.day_number) })}${c.remind_at ? ` · ${clock(c.remind_at)}` : ''}</p></div>${petal(ico, { a, size: 44 })}</div>
      <button class="task" role="checkbox" aria-checked=${String(c.today_done)} data-f=${`t-${c.id}`} onclick=${e => tick(e, c)}><span class="tickbox" aria-checked=${String(c.today_done)}>${c.today_done ? icon('check') : ''}</span><span class="grow"><span class="small muted">${t('Today')}</span><br><b>${t(c.task)}</b></span></button>
      <div class="row between"><button class="btn s quiet" onclick=${() => remind(c)}>${icon('bell')}${c.remind_at ? t('Change reminder') : t('Add a reminder')}</button><button class="btn s quiet" onclick=${async e => { if (await confirm({ title: t('Leave this challenge?'), text: t('Your ticked days are kept in your history. You can join again from day one.'), action: t('Leave') })) act(e, async () => { await send('PATCH', `/enrolments/${c.id}`, { leave: true }); await reload(); }); }}>${t('Leave')}</button></div></article>`; };
  const page = live(() => {
    const now = d.mine.filter(m => m.status === 'active'), joined = new Set(now.map(m => m.slug));
    return html`<div class="stack" style="--g:22px" data-a="challenge">${head({ title: t('Challenges'), text: t('Small daily missions, at your own pace. There are no leaderboards.') })}
      ${now.length ? html`<div class="grid" style="--min:min(100%,360px)">${now.map(active)}</div>` : ''}
      <section class="stack"><h2>${now.length ? t('Find another') : t('Pick your first mission')}</h2><div class="grid" style="--min:250px">${d.all.map(c => { const [ico, a] = look(c.slug); return html`<button class="card mission-card" data-a=${a} onclick=${() => details(c)}><span class="mission-top">${petal(ico, { a, size: 56 })}<span class="days"><b>${num(c.days)}</b> ${t('days')}</span></span><h3>${t(c.title)}</h3><p class="small">${t(c.summary)}</p><span class="row between small"><span class="tag" data-a="challenge">${icon('trophy')}${t(c.badge)}</span>${joined.has(c.slug) ? html`<span class="tag" data-a="move">${icon('check')}${t('Joined')}</span>` : c.premium && !d.premium ? html`<span class="tag" data-a="ai">${icon('star')}${t('Premium')}</span>` : ''}</span></button>`; })}</div></section>
      ${card(t('My badges'), d.badges.length ? html`<ul class="badges">${d.badges.map(b => html`<li>${petal('trophy', { a: 'challenge', size: 64 })}<b>${t(b.title)}</b></li>`)}</ul>` : html`<p class="muted">${t('Finish a challenge to earn its badge.')}</p>`, { actions: html`<span class="small muted">${plural(d.badges.length, '{n} badge', '{n} badges')}</span>` })}</div>`;
  });
  return page;
}
