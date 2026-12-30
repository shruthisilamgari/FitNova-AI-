import { html, live, mount } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { bloom, fullness } from '../core/bloom.js';
import { dish } from '../core/dish.js';
import { figure } from '../core/figure.js';
import { chart, series } from '../core/charts.js';
import { t, num, day, clock, duration, plural, volume } from '../core/i18n.js';
import { get, save, send } from '../core/api.js';
import { state, cat, cats } from '../core/store.js';
import { act, card, petal, saved, seg, notice, meter, toast } from '../core/ui.js';
import { themeSwitch, setUnread } from '../shell.js';
import { installBox } from '../core/install.js';

export const FOCUS = { strength: ['squat', 'Strength'], cardio: ['high-knees', 'Cardio'], yoga: ['warrior-2', 'Yoga'], flexibility: ['hamstring-stretch', 'Flexibility'], mobility: ['cat-cow', 'Mobility'], dance: ['free-dance', 'Dance'], breathing: ['belly-breathing', 'Breathing'], meditation: ['breath-meditation', 'Meditation'], mind: ['breath-meditation', 'Calm'], outdoor: ['walk-run', 'Outdoor'] };
export const focusArt = f => (FOCUS[f] ?? FOCUS.strength)[0];
export const MOODS = [['great', '#FFD66B'], ['good', '#83DFC0'], ['okay', '#83C9F4'], ['low', '#B9A2F5'], ['stressed', '#FFA9C5']];
const FACE = { great: 'M-9 3Q0 14 9 3Z', good: 'M-8 4Q0 11 8 4', okay: 'M-7 6H7', low: 'M-7 9Q0 2 7 9', stressed: 'M-8 6l4-3 4 4 4-4 4 3' };
export const face = m => `<svg viewBox="-22 -22 44 44" aria-hidden="true"><circle r="20" fill="${Object.fromEntries(MOODS)[m]}"/><circle cx="-7" cy="-4" r="2.400" fill="#37354A"/><circle cx="7" cy="-4" r="2.400" fill="#37354A"/><path d="${FACE[m]}" fill="${m === 'great' ? '#37354A' : 'none'}" stroke="#37354A" stroke-width="2.400" stroke-linecap="round" stroke-linejoin="round"/></svg>`;

export default async function dashboard() {
  let d = await get('/dashboard');
  setUnread(d.unread);
  const first = state.me.profile.full_name.split(' ')[0];
  const hello = d.hour < 12 ? t('Good morning, {name}', { name: first }) : d.hour < 17 ? t('Good afternoon, {name}', { name: first }) : t('Good evening, {name}', { name: first });
  const again = async () => { d = await get('/dashboard'); page.update(); };

  const petals = () => {
    const w = d.water, meals = d.reminders.filter(r => r.status === 'done').length;
    return [
      ['move', 'move', 'dumbbell', t('Move'), d.bloom.move >= 1 ? t('Done for today') : d.workout ? t('{m} min planned', { m: num(d.workout.minutes) }) : t('A walk or sport counts'), '/app/fitness'],
      ['meals', 'nutrition', 'bowl', t('Meals'), d.bloom.meals ? plural(Math.round(d.bloom.meals * 3), '{n} of 3 meals noted', '{n} of 3 meals noted') : meals ? t('Started') : t('Note what you eat'), '/app/meals'],
      ['water', 'wellness', 'drop', t('Water'), w.goal ? t('{a} of {b}', { a: volume(w.total), b: volume(w.goal) }) : t('{a} today', { a: volume(w.total) }), '/app/water'],
      ['challenge', 'challenge', 'trophy', t('Challenge'), d.challenges.length ? (d.challenges.every(c => c.today_done) ? t('Done for today') : t('One small task')) : t('Join one you like'), '/app/challenges'],
      ['learn', 'ai', 'book', t('Learn'), d.bloom.learn ? t('Done for today') : t('Open an exercise or ask a question'), '/app/workouts'],
      ['checkin', 'main', 'smile', t('Check in'), d.checkin ? cat('moods', d.checkin.mood) : t('How are you today?'), '#checkin'],
    ];
  };
  const share = () => Math.round(fullness(d.bloom) * 100);
  const hero = () => html`<section class="today"><div class="today-bloom">${bloom({ values: d.bloom, animate: true, label: t('Your day is {n} percent in bloom', { n: share() }) })}</div>
    <div class="today-text"><p class="on-page">${day(d.today, { weekday: 'long', day: 'numeric', month: 'long' })}</p><h1 tabindex="-1">${hello}</h1>
      <p class="lead">${share() === 0 ? t('Six petals are waiting. Any one of them is a good start.') : share() >= 99 ? t('Your whole flower is open. Enjoy the rest of your day.') : t('Your flower is opening. Pick any petal next.')}</p>
      <ul class="petal-list">${petals().map(([k, a, ico, label, text, link]) => html`<li><a href=${link} data-a=${a} onclick=${e => { if (link[0] === '#') { e.preventDefault(); const el = document.getElementById('checkin'); el.scrollIntoView({ behavior: 'smooth', block: 'center' }); el.querySelector('button')?.focus({ preventScroll: true }); } }}>${petal(ico, { a, soft: !(d.bloom[k] > 0), size: 42 })}<span><b>${label}</b><br><span class="small on-page">${text}</span></span></a></li>`)}</ul></div></section>`;

  const movement = () => {
    const w = d.workout, n = d.next_workout, pr = d.programme;
    const top = pr ? html`<span class="tag">${t('Week {n} of {total}', { n: num(pr.week), total: num(pr.weeks) })} · ${t(pr.phase_name)}</span>` : '';
    if (!w) return card(t('Today’s movement'), html`<div class="row nowrap" style="--g:18px"><div style="width:130px">${figure('walk-run')}</div><div class="stack grow" style="--g:8px"><h3>${t('A rest day')}</h3><p class="muted">${n ? t('Next up: {title} on {day}.', { title: t(n.title), day: day(n.day, { weekday: 'long' }) }) : t('Nothing is planned yet.')}</p><div class="row"><a class="btn s" href="/app/activity">${t('Log a walk or sport')}</a><a class="btn s quiet" href="/app/fitness">${t('See the week')}</a></div></div></div>`, { a: 'move', actions: top });
    return card(t('Today’s movement'), html`<div class="today-move"><div>${figure(focusArt(w.focus))}</div><div class="stack" style="--g:10px"><h3 style="font-size:1.4rem">${t(w.title)}</h3><p class="muted">${duration(w.minutes)} · ${cat('places', w.place)} · ${plural(w.count, '{n} movement', '{n} movements')}</p>${w.done_count && w.status !== 'done' ? meter(w.done_count / w.count, t('{a} of {b} done', { a: num(w.done_count), b: num(w.count) })) : ''}
      <div class="row">${w.status === 'done' ? html`<span class="tag">${icon('check')}${t('Finished')}</span><a class="btn s" href=${`/app/fitness/${w.id}`}>${t('Look back')}</a>` : html`<a class="btn primary" href=${`/app/fitness/${w.id}`}>${icon('play')}${w.done_count ? t('Continue') : t('Start')}</a>`}</div></div></div>`, { a: 'move', actions: top });
  };
  const meals = () => {
    const status = Object.fromEntries(d.reminders.map(r => [r.slot, r]));
    return card(t('Today’s meals'), d.meals.length ? html`<ul class="meal-strip">${[...d.meals].sort((a, b) => cats('slots').indexOf(a.slot) - cats('slots').indexOf(b.slot)).map(m => html`<li><a href=${m.recipe ? `/app/recipes/${m.recipe.slug}` : '/app/nutrition'}>${m.recipe ? dish(m.recipe.art) : petal('bowl', { soft: true, size: 74 })}<span class="small muted">${cat('slots', m.slot)}${status[m.slot]?.enabled ? ` · ${clock(status[m.slot].at)}` : ''}</span><b>${m.recipe ? m.recipe.title : m.custom_title}</b>${status[m.slot]?.status === 'done' ? html`<span class="tag" data-a="move">${icon('check')}${t('Eaten')}</span>` : ''}</a></li>`)}</ul>`
      : html`<div class="row nowrap" style="--g:16px"><div style="width:120px">${dish('bowl:#F2C14E:leaf,tomato,carrot')}</div><div class="stack" style="--g:10px"><p>${t('No meals are planned for today. A plan takes one tap.')}</p><a class="btn s fill" href="/app/nutrition">${t('Plan my meals')}</a></div></div>`, { a: 'nutrition', actions: html`<a class="link" href="/app/nutrition">${t('Meal plan')}</a>` });
  };
  const water = () => {
    const w = d.water;
    return card(t('Water'), html`<div class="stack"><div class="glasses" role="img" aria-label=${t('{a} today', { a: volume(w.total) })}>${Array.from({ length: Math.min(12, Math.max(6, Math.ceil((w.goal ?? 0) / w.glass), Math.ceil(w.total / w.glass))) }, (_, i) => html`<i class=${w.total >= (i + 1) * w.glass ? 'full' : w.total > i * w.glass ? 'part' : ''}></i>`)}</div>
      <div class="row between"><p><b class="big-num num">${volume(w.total)}</b> <span class="muted">${w.goal ? t('of {b}', { b: volume(w.goal) }) : t('today')}</span></p><button class="btn s fill" onclick=${e => act(e, async () => { const r = await save('POST', '/water', { ml: w.glass }, t('{n} of water', { n: volume(w.glass) })); if (r.pending) { d.water.total += w.glass; page.update(); saved(r); } else await again(); })}>${icon('plus')}${volume(w.glass)}</button></div></div>`, { a: 'wellness', actions: html`<a class="link" href="/app/water">${t('Open')}</a>` });
  };
  let energy = d.checkin?.energy ?? 0, mood = d.checkin?.mood ?? '';
  const checkin = () => {
    const el = card(t('How are you today?'), html`<div class="stack"><div class="faces" role="group" aria-label=${t('Mood')}>${MOODS.map(([m]) => html`<button aria-pressed=${String(mood === m)} data-f=${`mood-${m}`} onclick=${() => { mood = m; store(); }}><span ref=${x => { x.innerHTML = face(m); }}></span>${cat('moods', m)}</button>`)}</div>
      <div class="row between"><span class="muted">${t('Energy')}</span><div class="bolts" role="group" aria-label=${t('Energy')}>${[1, 2, 3, 4, 5].map(n => html`<button class=${n <= energy ? 'on' : ''} aria-pressed=${String(energy === n)} aria-label=${t('{n} of 5', { n: num(n) })} data-f=${`en-${n}`} onclick=${() => { energy = n; store(); }}>${icon('bolt')}</button>`)}</div></div>${mood && energy ? '' : html`<p class="small muted">${t('Pick a face and your energy. Only you see this.')}</p>`}</div>`, { a: 'main' });
    el.id = 'checkin';
    return el;
  };
  async function store() {
    page.update();
    if (!mood || !energy) return;
    try { const r = await save('PUT', '/checkin', { mood, energy }, t('Check in')); d.checkin = { mood, energy }; d.bloom.checkin = 1; page.update(); saved(r); } catch (e) { toast(t(e.message), { ico: 'alert' }); }
  }
  const challenge = () => (d.challenges.length ? card(t('Challenges'), html`<ul class="list">${d.challenges.map(c => html`<li>${petal('trophy', { a: 'challenge', soft: !c.today_done })}<div class="grow"><b>${t(c.title)}</b><br><span class="small muted">${t(c.task)}</span>${html`<div style="margin-top:6px">${meter(c.done / c.days, t('{a} of {b} days', { a: num(c.done), b: num(c.days) }))}</div>`}</div><button class=${`btn s ${c.today_done ? '' : 'fill'}`} aria-pressed=${String(c.today_done)} onclick=${e => act(e, async () => { const r = await save('PUT', `/enrolments/${c.id}/today`, { done: !c.today_done }, t(c.title)); if (r.pending) { c.today_done = !c.today_done; page.update(); saved(r); } else { if (r.earned) toast(t('You earned the {badge} badge!', { badge: t(r.earned) }), { ico: 'trophy' }); await again(); } })}>${c.today_done ? icon('check') : ''}${c.today_done ? t('Done') : t('Mark done')}</button></li>`)}</ul>`, { a: 'challenge' })
    : card(t('Challenges'), html`<div class="row nowrap">${petal('trophy', { a: 'challenge', size: 54 })}<div class="stack" style="--g:8px"><p>${t('Seven, ten or thirty days of one small habit. Pick one that sounds fun.')}</p><a class="btn s" href="/app/challenges">${t('Browse challenges')}</a></div></div>`, { a: 'challenge' }));
  const week = () => card(t('Active minutes this week'), html`${chart({ title: t('Active minutes'), points: series(d.week.days, x => (x.day > d.today ? null : x.workout_minutes + x.sport_minutes)), unit: v => duration(v), height: 170 })}`, { a: 'move', actions: html`<a class="link" href="/app/progress">${t('All progress')}</a>` });
  const recipe = () => (d.recipe ? card(t('Recipe of the day'), html`<a class="feature" href=${`/app/recipes/${d.recipe.slug}`}>${dish(d.recipe.art)}<div><h3>${d.recipe.title}</h3><p class="muted">${t(d.recipe.summary)}</p><p class="small">${duration(d.recipe.minutes)} · ${t(d.recipe.cuisine)}</p></div></a>`, { a: 'nutrition' }) : '');
  const review = () => (d.review_ready ? notice(html`<b>${t('Your weekly review is ready.')}</b> ${t('See what went well and choose which changes you want.')}`, { ico: 'chart', a: 'challenge', action: html`<a class="btn s" href="/app/progress?view=weekly">${t('Open my review')}</a>` }) : '');
  const page = live(() => html`<div class="dash"><div class="row dash-tools"><div class="end">${themeSwitch()}</div></div>${hero()}${review()}<div class="dash-grid"><div class="stack">${movement()}${meals()}${week()}</div><div class="stack">${water()}${checkin()}${challenge()}${recipe()}${installBox()}</div></div></div>`);
  return page;
}
