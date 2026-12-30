import { html, live, debounce, mount } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { t, num, day, addDays, listOf } from '../core/i18n.js';
import { get, save } from '../core/api.js';
import { state, cat, cats } from '../core/store.js';
import { act, card, choices, field, head, modal, notice, petal, saved, stepper, oops } from '../core/ui.js';
import { chart, series } from '../core/charts.js';
import { recipePicker } from '../core/recipes-ui.js';
import { GROUP, groupTags } from './recipe.js';

const MAIN = [['kcal', 'Energy', 'kcal'], ['protein', 'Protein', 'g'], ['carbs', 'Carbohydrate', 'g'], ['fat', 'Fat', 'g'], ['fibre', 'Fibre', 'g'], ['sugars', 'Sugars', 'g'], ['sodium', 'Sodium', 'mg'], ['calcium', 'Calcium', 'mg'], ['iron', 'Iron', 'mg']];
const SLOTS = () => [...cats('slots'), 'drink'];
const slotName = s => (s === 'drink' ? t('Drinks') : cat('slots', s));

export function logMeal(onDone, { day: when = state.me.today, slot = 'breakfast' } = {}) {
  let tab = 'recipe', q = 1, grams = 100, food = null;
  const add = async (e, body, label) => act(e, async () => { const r = await save('POST', '/meals', { slot, day: when, ...body }, label); m.close(); saved(r, t('Added to your meal log.')); onDone(r); });
  const foods = () => {
    const out = html`<div></div>`;
    const find = debounce(async v => { try { const list = await get(`/recipes/foods?q=${encodeURIComponent(v)}`, { cache: false }); mount(out, choices({ options: list.map(f => [f.key, t(f.name)]), value: food, onChange: k => { food = list.find(f => f.key === k); } })); } catch (err) { oops(err); } }, 220);
    find('');
    return html`<div class="stack"><input type="search" aria-label=${t('Search foods')} placeholder=${t('Search foods, for example banana')} oninput=${e => find(e.target.value.trim())}>${out}<div class="row between">${stepper({ value: grams, min: 5, max: 1500, step: 5, show: v => `${num(v)} g`, onChange: v => { grams = v; }, label: t('Grams') })}<button class="btn primary" onclick=${e => { if (food) add(e, { food_key: food.key, quantity: grams }, food.name); }}>${t('Add')}</button></div></div>`;
  };
  const own = () => { const f = field({ label: t('What did you have?'), name: 'title', maxlength: 160, placeholder: t('For example: thali at the canteen') }); return html`<div class="stack">${f}<p class="small muted">${t('Meals in your own words are kept without nutrition values, so nothing is guessed.')}</p><button class="btn primary" style="align-self:flex-start" onclick=${e => { const v = f.querySelector('input').value.trim(); if (v) add(e, { title: v, quantity: 1 }, v); }}>${t('Add')}</button></div>`; };
  const box = live(() => html`<div class="stack" style="--g:18px"><div class="field"><span class="label">${t('Meal')}</span>${choices({ options: SLOTS().map(k => [k, slotName(k)]), value: slot, onChange: v => { slot = v; } })}</div>
    ${choices({ style: 'seg', options: [['recipe', t('Recipe'), 'book'], ['food', t('Single food'), 'leaf'], ['own', t('My own words'), 'edit']], value: tab, onChange: v => { tab = v; box.update(); } })}
    ${tab === 'recipe' ? html`<div class="stack"><div class="row"><span>${t('Servings')}</span>${stepper({ value: q, min: .5, max: 6, step: .5, show: v => num(v, 1), onChange: v => { q = v; }, label: t('Servings') })}</div>${recipePicker(r => add(null, { recipe_slug: r.slug, quantity: q }, r.title))}</div>` : tab === 'food' ? foods() : own()}</div>`);
  const m = modal({ title: t('Log a meal'), a: 'nutrition', body: box });
}

export default async function meals() {
  let at = state.me.today, metric = 'kcal', d = await get(`/meals?day=${at}`);
  const reload = async () => { try { d = await get(`/meals?day=${at}`); page.update(); } catch (e) { oops(e); } };
  const go = by => { at = addDays(at, by); reload(); };
  const minor = state.me.is_minor;
  const page = live(() => {
    const by = Object.groupBy(d.items, i => i.slot);
    return html`<div class="stack" style="--g:18px" data-a="nutrition">${head({ title: t('Meal Tracker'), text: minor ? t('Note your meals and see how colourful your plate is.') : t('Note your meals. Nutrition values are estimates, and you can ignore them.'), actions: html`<button class="btn primary" onclick=${() => logMeal(reload, { day: at })}>${icon('plus')}${t('Log a meal')}</button>` })}
      <div class="row nowrap"><button class="icon-btn" data-f="p" aria-label=${t('Previous day')} onclick=${() => go(-1)}>${icon('left')}</button><h2>${at === state.me.today ? t('Today') : day(at, { weekday: 'long', day: 'numeric', month: 'short' })}</h2><button class="icon-btn" data-f="n" aria-label=${t('Next day')} disabled=${at >= state.me.today} onclick=${() => go(1)}>${icon('right')}</button></div>
      <div class="split"><div class="stack">${SLOTS().filter(s => s !== 'drink' || by.drink).map(s => html`<section class="card slot"><header><h3>${slotName(s)}</h3><button class="icon-btn s" aria-label=${t('Add to {meal}', { meal: slotName(s) })} onclick=${() => logMeal(reload, { day: at, slot: s })}>${icon('plus')}</button></header>${by[s] ? html`<ul class="list">${by[s].map(i => html`<li><div class="grow"><b>${t(i.title)}</b>${i.source === 'photo' ? html` <span class="tag" data-a="ai">${t('Photo estimate')}</span>` : ''}<br><span class="small muted">${i.food_key ? `${num(i.quantity)} g` : i.quantity !== 1 ? t('{n} servings', { n: num(i.quantity, 1) }) : ''}${i.nutrition?.kcal != null ? ` ${i.food_key || i.quantity !== 1 ? '· ' : ''}${num(i.nutrition.kcal)} kcal` : ''}</span><div class="chips" style="gap:5px;margin-top:3px">${groupTags(i.groups)}</div></div><button class="icon-btn s" aria-label=${t('Remove {name}', { name: t(i.title) })} onclick=${e => act(e, async () => { const r = await save('DELETE', `/meals/${i.id}`, null, `${t('Remove')}: ${t(i.title)}`); if (r.pending) { d.items = d.items.filter(x => x !== i); page.update(); saved(r); } else await reload(); })}>${icon('trash')}</button></li>`)}</ul>` : html`<p class="small muted">${t('Nothing noted.')}</p>`}</section>`)}</div>
      <aside class="stack">${card(t('Food groups today'), html`<ul class="groups">${['vegetables', 'fruit', 'grains', 'protein', 'dairy'].map(g => { const [l, a, i] = GROUP[g], n = d.groups[g] ?? 0; return html`<li>${petal(i, { a, soft: !n, size: 44 })}<span class="small"><b>${t(l)}</b><br><span class="muted">${n ? t(n === 1 ? '{n} time' : '{n} times', { n: num(n) }) : t('Not yet')}</span></span></li>`; })}</ul>`)}
        ${d.totals ? card(t('Day total, estimated'), html`<div><table class="facts"><tbody>${MAIN.map(([k, l, u]) => html`<tr><th scope="row">${t(l)}</th><td class="num">${num(d.totals[k] ?? 0, k === 'iron' ? 1 : 0)} ${u}</td></tr>`)}</tbody></table>${d.without_values.length ? html`<p class="small muted" style="margin-top:8px">${t('Without values: {items}.', { items: listOf(d.without_values) })}</p>` : ''}<p class="small muted" style="margin-top:8px">${t('Food values: {source}.', { source: d.source })}</p></div>`) : ''}
        ${card(t('Last seven days'), d.totals ? html`<div class="stack">${choices({ style: 'seg', options: MAIN.slice(0, 5).map(([k, l]) => [k, t(l)]), value: metric, onChange: v => { metric = v; page.update(); } })}${(() => { const [, l, u] = MAIN.find(m => m[0] === metric); return chart({ title: t(l), points: series(d.week, w => (w.meals ? w.values?.[metric] ?? null : null)), unit: v => `${num(v)} ${u}`, height: 210 }); })()}</div>` : chart({ title: t('Food groups a day'), points: series(d.week, w => (w.meals ? w.groups : null)), max: 5, height: 210 }))}
        ${notice(t('Photo of your plate? The food scanner suggests what it sees, and you decide what to save.'), { ico: 'scan', action: html`<a class="link" data-a="ai" href="/app/scanner">${t('Open the food scanner')}</a>` })}</aside></div></div>`;
  });
  return page;
}
