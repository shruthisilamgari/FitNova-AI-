import { html, live, mount } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { dish } from '../core/dish.js';
import { t, num, duration, listOf, addDays, day } from '../core/i18n.js';
import { get, save, send } from '../core/api.js';
import { state, cat, cats } from '../core/store.js';
import { act, choices, confirm, head, modal, notice, petal, saved, stepper, toast } from '../core/ui.js';
import { heart, dietTag, recipeCard } from '../core/recipes-ui.js';
import { translateBar } from '../core/exercise.js';
import { go } from '../core/router.js';
import { openPanel } from '../shell.js';

const NUTRIENTS = [['kcal', 'Energy', 'kcal'], ['protein', 'Protein', 'g'], ['carbs', 'Carbohydrate', 'g'], ['fat', 'Fat', 'g'], ['fibre', 'Fibre', 'g'], ['sugars', 'Sugars', 'g'], ['sodium', 'Sodium', 'mg'], ['calcium', 'Calcium', 'mg'], ['iron', 'Iron', 'mg']];
export const GROUP = { vegetables: ['Vegetables', 'move', 'leaf'], fruit: ['Fruit', 'wellness', 'heart'], grains: ['Grains', 'challenge', 'bowl'], protein: ['Protein foods', 'main', 'plate'], dairy: ['Milk foods', 'nutrition', 'drop'], nuts: ['Nuts and seeds', 'ai', 'leaf'], fats: ['Oils and seeds', 'ai', 'drop'], sweets: ['Sweet extras', 'wellness', 'star'], drinks: ['Drinks', 'nutrition', 'drop'] };
export const groupTags = groups => groups.map(g => { const [l, a, i] = GROUP[g] ?? [g, 'main', 'bowl']; return html`<span class="tag" data-a=${a}>${icon(i)}${t(l)}</span>`; });
/** Scales a written amount such as "1 1/2 cups" when the numbers at its start are simple. */
export function scale(amount, by) {
  if (by === 1) return amount;
  const m = /^(\d+(?:\.\d+)?)?\s*(?:(\d+)\/(\d+))?(?=\s|$|[a-z])/i.exec(amount ?? '');
  if (!m || !m[0]) return amount;
  const v = ((+m[1] || 0) + (m[2] ? m[2] / m[3] : 0)) * by;
  if (!v) return amount;
  const whole = Math.floor(v + .02), rest = v - whole, near = [[.25, '1/4'], [.33, '1/3'], [.5, '1/2'], [.67, '2/3'], [.75, '3/4']].find(([f]) => Math.abs(rest - f) < .06);
  const text = v >= 10 ? num(Math.round(v)) : near ? `${whole ? `${whole} ` : ''}${near[1]}` : num(v, 1);
  return text + amount.slice(m[0].length);
}
/** The measures recipes are written in: for one or less, and for more. */
const MEASURES = { cup: ['{n} cup', '{n} cups'], tbsp: ['{n} tbsp', '{n} tbsp'], tsp: ['{n} tsp', '{n} tsp'], clove: ['{n} clove', '{n} cloves'], inch: ['{n} inch', '{n} inches'], slice: ['{n} slice', '{n} slices'], leaf: ['{n} leaf', '{n} leaves'], pod: ['{n} pod', '{n} pods'], pinch: ['{n} pinch', '{n} pinches'], small: ['{n} small', '{n} small'], medium: ['{n} medium', '{n} medium'], large: ['{n} large', '{n} large'], 'small head': ['{n} small head', '{n} small heads'] };
const SINGULAR = { cups: 'cup', cloves: 'clove', inches: 'inch', slices: 'slice', leaves: 'leaf', pods: 'pod', pinches: 'pinch', 'small heads': 'small head' };
/** A written amount with its measure in the member's language: "1 1/2 cups" stays readable everywhere. */
export function measure(amount) {
  const m = /^([\d.,/ ]*\d)\s+([a-z ]+)$/.exec(amount ?? ''), words = m && MEASURES[SINGULAR[m[2]] ?? m[2]];
  return words ? t(words[/^(1|\d\/\d)$/.test(m[1]) ? 0 : 1], { n: m[1] }) : amount;
}

export default async function recipe({ params }) {
  const r = await get(`/recipes/${encodeURIComponent(params.slug)}`);
  let servings = r.servings, parts = null;
  const x = k => parts?.[k] ?? (Array.isArray(r[k]) ? r[k].map(s => t(s)) : t(r[k]));
  const n = r.nutrition, minor = !n.per_serving;
  function toPlan() {
    let when = state.me.today, slot = ['breakfast', 'lunch', 'dinner'].find(s => r.categories.includes(s)) ?? 'evening';
    modal({ title: t('Add to my meal plan'), a: 'nutrition', body: html`<div class="stack"><div class="field"><span class="label">${t('Day')}</span>${choices({ options: Array.from({ length: 7 }, (_, i) => addDays(state.me.today, i)).map((d, i) => [d, i ? day(d, { weekday: 'short', day: 'numeric' }) : t('Today')]), value: when, onChange: v => { when = v; } })}</div><div class="field"><span class="label">${t('Meal')}</span>${choices({ options: cats('slots').map(k => [k, cat('slots', k)]), value: slot, onChange: v => { slot = v; } })}</div></div>`,
      footer: close => [html`<button class="btn primary" onclick=${e => act(e, async () => { await send('PUT', '/meal-plan/item', { day: when, slot, recipe_slug: r.slug }); close(); toast(t('Added to your plan.'), { action: t('Open'), onAction: () => go('/app/nutrition') }); })}>${t('Add')}</button>`] });
  }
  function ate() {
    let slot = 'lunch', q = 1;
    modal({ title: t('Log this meal'), a: 'nutrition', body: html`<div class="stack"><div class="field"><span class="label">${t('Meal')}</span>${choices({ options: cats('slots').map(k => [k, cat('slots', k)]), value: slot, onChange: v => { slot = v; } })}</div><div class="field"><span class="label">${t('Servings')}</span>${stepper({ value: 1, min: .5, max: 6, step: .5, show: v => num(v, 1), onChange: v => { q = v; }, label: t('Servings') })}</div></div>`,
      footer: close => [html`<button class="btn primary" onclick=${e => act(e, async () => { const res = await save('POST', '/meals', { slot, recipe_slug: r.slug, quantity: q }, r.title); close(); saved(res, t('Added to today.')); })}>${t('Add')}</button>`] });
  }
  const body = live(() => html`<div class="split"><div class="stack">
    <section class="card"><header><h2>${t('Ingredients')}</h2>${stepper({ value: servings, min: 1, max: 20, show: v => (v === 1 ? t('{n} serving', { n: num(v) }) : t('{n} servings', { n: num(v) })), onChange: v => { servings = v; body.update(); }, label: t('Servings') })}</header>
      <ul class="ingredients">${r.ingredients.map((i, k) => html`<li><label class="check"><input type="checkbox"><span>${parts?.ingredients?.[k] ?? t(i.label)}</span></label><b>${measure(scale(i.amount, servings / r.servings))}</b></li>`)}</ul>
      <button class="btn s" style="margin-top:12px" onclick=${e => act(e, async () => { await send('POST', `/recipes/${r.slug}/shopping`, { servings }); toast(t('Added to your shopping list.'), { action: t('Open'), onAction: () => go('/app/nutrition?view=shopping') }); })}>${icon('cart')}${t('Add to shopping list')}</button></section>
    <section class="card"><header><h2>${t('Method')}</h2></header>${r.rest_note ? notice(t(r.rest_note), { ico: 'clock', a: 'challenge' }) : ''}<ol class="steps">${x('steps').map(s => html`<li>${s}</li>`)}</ol></section>
    ${x('swaps').length || r.serving_note ? html`<section class="card" data-a="move"><header><h2>${t('Healthy swaps and serving ideas')}</h2></header><ul class="points">${x('swaps').map(s => html`<li>${s}</li>`)}${r.serving_note ? html`<li>${x('serving_note')}</li>` : ''}</ul></section>` : ''}</div>
    <aside class="stack"><section class="card" data-a="main"><header><h2>${t('Allergens')}</h2></header>${r.allergens.length ? html`<div class="chips">${r.allergens.map(a => html`<span class=${`tag ${r.conflicts.includes(a) ? 'bad' : ''}`}>${icon('alert')}${cat('allergens', a)}</span>`)}</div>` : html`<p>${t('None of the ten allergens we track.')}</p>`}<p class="small muted" style="margin-top:10px">${t('Worked out from the ingredients. Check packets if you have an allergy.')}</p></section>
      <section class="card" data-a="nutrition"><header><h2>${minor ? t('Food groups') : t('Nutrition per serving')}</h2></header><div class="chips" style="margin-bottom:12px">${groupTags(n.groups)}</div>
      ${minor ? html`<p class="small muted">${t('A colourful mix of food groups through the day is a good aim.')}</p>` : html`<table class="facts"><tbody>${NUTRIENTS.filter(([k]) => n.per_serving[k] != null).map(([k, l, u]) => html`<tr><th scope="row">${t(l)}</th><td class="num">${num(n.per_serving[k], k === 'iron' ? 1 : 0)} ${u}</td></tr>`)}</tbody></table><p class="small muted" style="margin-top:10px">${t('Estimates from {source}. Real portions vary.', { source: n.source })}${n.proxies.length ? ` ${t('Similar foods stood in for: {items}.', { items: listOf(n.proxies.map(p => `${t(p.food)} (${t(p.uses)})`)) })}` : ''}${n.not_counted.length ? ` ${t('Not counted: {items}.', { items: listOf(n.not_counted.map(x => t(x))) })}` : ''}</p>`}</section>
      <button class="card tint row nowrap" data-a="ai" style="text-align:start" onclick=${() => openPanel(t('Can you suggest swaps for {name}?', { name: r.title }))}>${petal('chat', { a: 'ai', size: 46 })}<span><b>${t('Ask about this recipe')}</b><br><span class="small">${t('Swaps, side dishes or a simpler method.')}</span></span></button></aside></div>`);
  const about = html`<p class="lead">${t(r.summary)}</p>`;
  return html`<div class="stack" style="--g:18px"><a class="link" data-a="nutrition" href="/app/recipes">${t('Back to recipe books')}</a>
    <section class="recipe-hero" data-a="nutrition"><div class="recipe-hero-art">${dish(r.art, t('Drawing of {name}', { name: r.title }))}</div><div class="stack" style="--g:12px"><div class="row nowrap top between">${head({ title: r.title })}${heart(r)}</div>${about}
      <div class="chips">${dietTag(r)}<span class="tag">${icon('clock')}${t('{a} prep, {b} cooking', { a: duration(r.prep_minutes), b: duration(r.cook_minutes) })}</span><span class="tag" data-a="challenge">${t({ easy: 'Easy to make', medium: 'Some practice', hard: 'Takes skill' }[r.difficulty])}</span><span class="tag" data-a="wellness">${t(r.cuisine)}</span></div>
      ${r.origin === 'ai' ? notice(t('Created by AI for you. FitNova checked it against your profile, but please read the ingredients yourself.'), { ico: 'bolt' }) : ''}${r.conflicts.length ? notice(t('This contains {items}, which your profile avoids.', { items: listOf(r.conflicts.map(c => cat('allergens', c))) }), { ico: 'alert', a: 'main' }) : ''}
      <div class="row"><button class="btn primary" onclick=${toPlan}>${icon('calendar')}${t('Add to plan')}</button><button class="btn" onclick=${ate}>${icon('check')}${t('I ate this')}</button>${r.origin !== 'library' ? html`<button class="btn quiet danger" onclick=${async e => { if (await confirm({ title: t('Delete this recipe?'), text: t('It is also removed from your meal plan.'), action: t('Delete'), danger: true })) act(e, async () => { await send('DELETE', `/recipes/${r.slug}`); go('/app/recipes?mine=true'); }); }}>${icon('trash')}${t('Delete')}</button>` : ''}</div>
      ${r.origin === 'library' ? '' : translateBar('recipe', r.slug, p => { parts = p; mount(about, p?.summary ?? r.summary); body.update(); })}</div></section>${body}
    ${r.similar.length ? html`<section><h2 style="margin-bottom:12px">${t('You may also like')}</h2><div class="grid" style="--min:210px">${r.similar.map(s => recipeCard(s))}</div></section>` : ''}</div>`;
}
