import { html, live } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { dish } from '../core/dish.js';
import { t, num, day, addDays, duration, listOf } from '../core/i18n.js';
import { get, send, save } from '../core/api.js';
import { state, cat, cats, patchProfile } from '../core/store.js';
import { act, confirm, empty, field, head, load, modal, notice, petal, seg, stepper, toast } from '../core/ui.js';
import { recipePicker } from '../core/recipes-ui.js';
import { pieces } from '../core/prefs.js';
import { setQuery } from '../core/router.js';

export default async function nutrition({ query }) {
  let view = query.get('view') === 'shopping' ? 'shopping' : 'plan', start = state.me.week_start, plan = await get(`/meal-plan?start=${start}`), at = state.me.today, season = plan.season, missing = [];
  const reload = async () => { plan = await get(`/meal-plan?start=${start}`); page.update(); };
  const days = () => Array.from({ length: 7 }, (_, i) => addDays(start, i));
  const make = (e, from, count, note) => act(e, async () => { const r = await send('POST', '/meal-plan/generate', { start: from, days: count, season }); missing = r.no_match ?? []; plan = await get(`/meal-plan?start=${start}`); page.update(); toast(note); });
  async function whole(e) {
    const from = start < state.me.today ? state.me.today : start;
    if (plan.items.length && !(await confirm({ title: t('Plan these days again?'), text: t('Meals you wrote yourself stay. Suggested recipes from today onward are replaced.'), action: t('Plan again'), a: 'nutrition' }))) return;
    await make(e, from, Math.round((Date.parse(addDays(start, 7)) - Date.parse(from)) / 864e5), t('Your meals are planned.'));
  }
  function change(d, slot, item) {
    const put = async body => { await send('PUT', '/meal-plan/item', { day: d, slot, ...body }); m.close(); await reload(); toast(t('Changed.')); };
    const own = field({ label: t('Or write your own'), name: 'own', maxlength: 140, placeholder: t('For example: lunch with friends') });
    const m = modal({ title: `${cat('slots', slot)}, ${day(d)}`, a: 'nutrition', body: html`<div class="stack" style="--g:20px">${item?.recipe ? html`<section><h3 style="margin-bottom:6px">${t('Similar ideas')}</h3>${load(() => get(`/meal-plan/item/${item.id}/options`), list => html`<ul class="list">${list.map(r => html`<li><span style="width:64px">${dish(r.art)}</span><div class="grow"><b>${r.title}</b><br><span class="small muted">${duration(r.minutes)} · ${t(r.cuisine)}</span></div><button class="btn s" onclick=${e => act(e, () => put({ recipe_slug: r.slug }))}>${t('Choose')}</button></li>`)}</ul>`, 1)}</section>` : ''}
      <section><h3 style="margin-bottom:8px">${t('Find any recipe')}</h3>${recipePicker(r => put({ recipe_slug: r.slug }))}</section><div class="row nowrap" style="align-items:flex-end">${own}<button class="btn" onclick=${e => act(e, async () => { const v = own.querySelector('input').value.trim(); if (v) await put({ custom_title: v }); })}>${t('Save')}</button></div></div>`,
    footer: item ? close => [html`<button class="btn quiet danger" onclick=${e => act(e, async () => { await send('DELETE', `/meal-plan/item/${item.id}`); close(); await reload(); })}>${icon('trash')}${t('Clear this meal')}</button>`] : null });
  }
  function prefs() {
    const v = { ...state.me.profile }, p = pieces(v, (k, x) => { v[k] = x; }), keys = ['diet', 'allergies', 'intolerances', 'dislikes', 'cuisines', 'budget', 'pantry', 'max_cook_minutes'];
    modal({ title: t('My food choices'), wide: true, a: 'nutrition', body: html`<div class="stack" style="--g:24px">${[p.diet, p.allergies, p.intolerances, p.dislikes, p.cuisines, p.budget, p.cookTime, p.pantry].map(f => f())}</div>`, footer: close => [html`<button class="btn quiet" onclick=${close}>${t('Cancel')}</button>`, html`<button class="btn primary" onclick=${e => act(e, async () => { await patchProfile(Object.fromEntries(keys.map(k => [k, v[k]]))); close(); toast(t('Saved. Plan again to use your new choices.')); })}>${t('Save')}</button>`] });
  }
  const planView = () => {
    const items = plan.items.filter(i => i.day === at), by = Object.fromEntries(items.map(i => [i.slot, i])), past = at < state.me.today;
    return html`<div class="stack" style="--g:18px"><div class="row between"><div class="row nowrap"><button class="icon-btn" data-f="pw" aria-label=${t('Previous week')} onclick=${e => act(e, async () => { start = addDays(start, -7); at = start; await reload(); })}>${icon('left')}</button><h2>${day(start, { day: 'numeric', month: 'short' })} – ${day(addDays(start, 6), { day: 'numeric', month: 'short' })}</h2><button class="icon-btn" data-f="nw" aria-label=${t('Next week')} onclick=${e => act(e, async () => { start = addDays(start, 7); at = start; await reload(); })}>${icon('right')}</button></div>
      <div class="row"><select aria-label=${t('Season')} style="width:auto" onchange=${e => { season = e.target.value; }}>${cats('seasons').map(k => html`<option value=${k} selected=${k === season}>${cat('seasons', k)}</option>`)}</select><button class="btn primary" onclick=${whole} disabled=${addDays(start, 6) < state.me.today}>${icon('bolt')}${plan.items.length ? t('Plan the week again') : t('Plan my week')}</button></div></div>
      <div class="daytabs" role="tablist">${days().map(d => html`<button role="tab" aria-selected=${String(d === at)} data-f=${d} onclick=${() => { at = d; page.update(); }}><span class="small">${day(d, { weekday: 'short' })}</span><b class="num">${day(d, { day: 'numeric' })}</b><i class=${plan.items.some(i => i.day === d) ? 'on' : ''}></i></button>`)}</div>
      ${missing.length ? notice(t('No recipe fitted your choices for: {items}. Try more cooking time or cuisines.', { items: listOf([...new Set(missing.map(m => cat('slots', m.slot ?? m)))]) }), { ico: 'info', a: 'challenge' }) : ''}
      <div class="mealday">${cats('slots').map(slot => { const i = by[slot]; return html`<article class="card meal"><header><h3>${cat('slots', slot)}</h3>${past ? '' : html`<button class="icon-btn s" aria-label=${t('Change {name}', { name: cat('slots', slot) })} onclick=${() => change(at, slot, i)}>${icon(i ? 'swap' : 'plus')}</button>`}</header>
        ${i?.recipe ? html`<a href=${`/app/recipes/${i.recipe.slug}`}>${dish(i.recipe.art)}<b>${i.recipe.title}</b><span class="small muted">${duration(i.recipe.minutes)} · ${t(i.recipe.cuisine)}</span></a>` : i ? html`<div class="own">${petal('bowl', { soft: true, size: 70 })}<b>${i.custom_title}</b></div>` : html`<div class="own muted">${petal('plus', { soft: true, size: 60 })}<span>${past ? t('Nothing planned') : t('Add something')}</span></div>`}
        ${i && at <= state.me.today ? html`<button class="btn s" onclick=${e => act(e, async () => { const r = await save('POST', '/meals', { slot, day: at, ...(i.recipe ? { recipe_slug: i.recipe.slug } : { title: i.custom_title }) }, i.recipe?.title ?? i.custom_title); toast(r.pending ? t('Saved on this device. It will sync when you are online.') : t('Added to your meal log.')); })}>${icon('check')}${t('I ate this')}</button>` : ''}</article>`; })}</div>
      ${past ? '' : html`<div class="row"><button class="btn s" onclick=${e => make(e, at, 1, t('This day has new ideas.'))}>${icon('refresh')}${t('New ideas for this day')}</button></div>`}</div>`;
  };
  const shopping = () => {
    const box = load(() => get('/shopping'), items => {
      const label = field({ label: t('Add an item'), name: 'label', maxlength: 140 }), left = items.filter(i => !i.done), done = items.filter(i => i.done);
      const line = i => html`<li><label class="check grow"><input type="checkbox" checked=${i.done} onchange=${async e => { i.done = e.target.checked; await act(null, () => save('PATCH', `/shopping/${i.id}`, { done: i.done }, i.label)); box.reload(true); }}><span style=${i.done ? 'text-decoration:line-through' : null}>${t(i.label)}</span></label><span class="muted small">${i.amount === 'a little' ? t('a little') : i.amount}</span></li>`;
      return html`<div class="split"><section class="card" data-a="nutrition"><header><h2>${t('Shopping list')}</h2>${done.length ? html`<button class="link" onclick=${e => act(e, async () => { await send('DELETE', '/shopping?only_done=true'); box.reload(true); })}>${t('Clear ticked')}</button>` : ''}</header>${items.length ? html`<ul class="list">${[...left, ...done].map(line)}</ul>` : empty({ title: t('Your list is empty'), text: t('Fill it from your meal plan, a recipe, or by hand.'), art: petal('cart', { a: 'nutrition', size: 64 }) })}</section>
        <aside class="stack">${fromPlan(box)}<section class="card"><form class="row nowrap" style="align-items:flex-end" onsubmit=${e => { e.preventDefault(); const v = label.querySelector('input').value.trim(); if (v) act(e.submitter, async () => { await save('POST', '/shopping', { label: v }, v); box.reload(true); }); }}>${label}<button class="btn" type="submit">${t('Add')}</button></form></section></aside></div>`;
    });
    return box;
  };
  let people = 2, span = 7;
  const fromPlan = box => html`<section class="card tint" data-a="move"><h3>${t('From my meal plan')}</h3><div class="stack" style="margin-top:12px"><div class="row between"><span>${t('People eating')}</span>${stepper({ value: people, min: 1, max: 12, onChange: v => { people = v; }, label: t('People eating') })}</div>${seg([[1, t('Today')], [3, t('{n} days', { n: num(3) })], [7, t('{n} days', { n: num(7) })]], span, v => { span = v; }, t('Days'))}<button class="btn primary" onclick=${e => act(e, async () => { await send('POST', '/shopping/from-plan', { start: state.me.today, days: span, people }); box.reload(true); toast(t('Your list is ready.')); })}>${icon('cart')}${t('Make my list')}</button><p class="small">${t('Amounts are added up across recipes. Items you typed stay.')}</p></div></section>`;
  const page = live(() => html`<div class="stack" style="--g:18px" data-a="nutrition">${head({ title: t('AI Nutrition Planner'), text: t('Five meals a day from the recipe books, matched to your food choices, season and cooking time.'), actions: html`<button class="btn" onclick=${prefs}>${icon('edit')}${t('My food choices')}</button>` })}
    ${seg([['plan', t('Meal plan'), 'calendar'], ['shopping', t('Shopping list'), 'cart']], view, v => { view = v; setQuery({ view: v === 'shopping' ? v : '' }); page.update(); }, t('View'))}${view === 'plan' ? planView() : shopping()}</div>`);
  return page;
}
