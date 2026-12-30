/** Recipe cards, favourites and the recipe editor, shared by every page that shows food. */
import { html, live, mount, debounce } from './dom.js';
import { icon } from './icons.js';
import { dish } from './dish.js';
import { t, num, duration, listOf } from './i18n.js';
import { get, send } from './api.js';
import { cat, cats } from './store.js';
import { act, choices, field, modal, oops, stepper, showErrors, toast, notice } from './ui.js';

export const BOOK_AREA = { veg: 'move', protein: 'nutrition', plant: 'ai' };
export const DIET_TAG = { vegan: ['Vegan', 'ai', 'lotus'], veg: ['Vegetarian', 'move', 'leaf'], egg: ['Contains egg', 'challenge', 'bowl'], fish: ['Fish', 'nutrition', 'bowl'], meat: ['Chicken', 'main', 'bowl'] };
export const dietTag = r => { const [label, a, ico] = DIET_TAG[r.diet_class] ?? DIET_TAG.veg; return html`<span class="tag" data-a=${a}>${icon(ico)}${t(label)}</span>`; };
/** Saves anything with a favourite mark. path and name are for things that are not recipes. */
export function heart(r, onChange, { path = `/recipes/${r.slug}`, name = r.title } = {}) {
  const b = html`<button class="icon-btn heart" aria-pressed=${String(!!r.favourite)} aria-label=${t('Favourite {name}', { name })} onclick=${async e => {
    e.preventDefault(); e.stopPropagation();
    r.favourite = !r.favourite; paint();
    try { await send('PUT', `${path}/favourite`, { on: r.favourite }); onChange?.(r); } catch (err) { r.favourite = !r.favourite; paint(); oops(err); }
  }}></button>`;
  const paint = () => { mount(b, icon(r.favourite ? 'heartFull' : 'heart')); b.setAttribute('aria-pressed', String(r.favourite)); };
  paint();
  return b;
}
export const clash = r => (r.conflicts?.length ? html`<span class="tag" data-a="main">${icon('alert')}${t('Contains {items}', { items: listOf(r.conflicts.map(c => cat('allergens', c))) })}</span>` : '');
export const recipeCard = (r, { onHeart } = {}) => html`<article class="card recipe" data-a="nutrition"><a href=${`/app/recipes/${r.slug}`} aria-label=${r.title}><div class="recipe-art">${dish(r.art)}</div><h3>${r.title}</h3></a><p class="small muted">${duration(r.minutes)} · ${t(r.cuisine)}</p><div class="chips" style="--g:6px;gap:6px">${dietTag(r)}${r.origin === 'ai' ? html`<span class="tag" data-a="ai">${t('AI recipe')}</span>` : r.origin === 'custom' ? html`<span class="tag" data-a="challenge">${t('My recipe')}</span>` : ''}${clash(r)}</div>${heart(r, onHeart)}</article>`;

/** A search box that lists recipes and calls back with the chosen one. */
export function recipePicker(onPick, extra = '') {
  const out = html`<div></div>`;
  const find = debounce(async q => {
    try {
      const { items } = await get(`/recipes?fits_me=true&q=${encodeURIComponent(q)}${extra}`, { cache: false });
      mount(out, items.length ? html`<ul class="list">${items.slice(0, 24).map(r => html`<li><span style="width:66px">${dish(r.art)}</span><div class="grow"><b>${r.title}</b><br><span class="small muted">${duration(r.minutes)} · ${t(r.cuisine)}</span></div><button class="btn s" onclick=${e => act(e, () => onPick(r))}>${t('Choose')}</button></li>`)}</ul>` : html`<p class="muted">${t('No recipe matches that suits your food choices.')}</p>`);
    } catch (e) { oops(e); }
  }, 250);
  find('');
  return html`<div class="stack"><input type="search" aria-label=${t('Search recipes')} placeholder=${t('Search recipes')} oninput=${e => find(e.target.value.trim())}>${out}</div>`;
}

export function editRecipe(onSaved) {
  const v = { categories: ['lunch'], servings: 2, diet_class: 'veg', ingredients: [{}, {}], steps: ['', ''] };
  const rows = live(() => html`<div class="stack" style="--g:8px">${v.ingredients.map((i, n) => html`<div class="ing-row"><input aria-label=${t('Ingredient {n}', { n: num(n + 1) })} placeholder=${t('Ingredient')} maxlength="140" list="foods" value=${i.label ?? ''} oninput=${e => { i.label = e.target.value; suggest(e.target.value); }} onchange=${e => { i.food_key = foods.find(f => t(f.name).toLowerCase() === e.target.value.toLowerCase())?.key ?? null; }}>
    <input type="number" inputmode="decimal" min="0" max="10000" aria-label=${t('Grams')} placeholder=${t('Grams')} value=${i.grams ?? ''} oninput=${e => { i.grams = +e.target.value || 0; }}><button type="button" class="icon-btn s" aria-label=${t('Remove')} onclick=${() => { v.ingredients.splice(n, 1); rows.update(); }}>${icon('x')}</button></div>`)}<button type="button" class="btn s" style="align-self:flex-start" onclick=${() => { v.ingredients.push({}); rows.update(); }}>${icon('plus')}${t('Add ingredient')}</button></div>`);
  const steps = live(() => html`<div class="stack" style="--g:8px">${v.steps.map((s, n) => html`<div class="row nowrap"><textarea rows="2" style="min-height:58px" aria-label=${t('Step {n}', { n: num(n + 1) })} placeholder=${t('Step {n}', { n: num(n + 1) })} maxlength="500" oninput=${e => { v.steps[n] = e.target.value; }} value=${s}></textarea><button type="button" class="icon-btn s" aria-label=${t('Remove')} onclick=${() => { v.steps.splice(n, 1); steps.update(); }}>${icon('x')}</button></div>`)}<button type="button" class="btn s" style="align-self:flex-start" onclick=${() => { v.steps.push(''); steps.update(); }}>${icon('plus')}${t('Add step')}</button></div>`);
  let foods = [];
  const names = html`<datalist id="foods"></datalist>`;
  const suggest = debounce(async q => { if (q.length < 2) return; try { foods = await get(`/recipes/foods?q=${encodeURIComponent(q)}`, { cache: false }); names.replaceChildren(...foods.map(f => new Option(t(f.name)))); } catch { /* suggestions are optional */ } }, 200);
  const form = html`<div class="stack" style="--g:18px">${names}${field({ label: t('Recipe name'), name: 'title', maxlength: 120, oninput: e => { v.title = e.target.value; } })}${field({ label: t('One line about it (optional)'), name: 'summary', maxlength: 400, oninput: e => { v.summary = e.target.value; } })}
    <div class="field"><span class="label">${t('Good for')}</span>${choices({ options: cats('categories').map(k => [k, cat('categories', k)]), value: v.categories, multi: true, onChange: x => { v.categories = x; } })}</div>
    <div class="row top" style="--g:24px">${field({ label: t('Preparation, minutes'), name: 'prep_minutes', type: 'number', min: 0, max: 600, value: 10, inputmode: 'numeric' })}${field({ label: t('Cooking, minutes'), name: 'cook_minutes', type: 'number', min: 0, max: 600, value: 20, inputmode: 'numeric' })}<div class="field"><span class="label">${t('Servings')}</span>${stepper({ value: 2, min: 1, max: 20, onChange: x => { v.servings = x; }, label: t('Servings') })}</div></div>
    <div class="field"><span class="label">${t('Ingredients')}</span><span class="hint">${t('Pick a suggested food to include nutrition values.')}</span>${rows}</div><div class="field"><span class="label">${t('Method')}</span>${steps}</div></div>`;
  modal({ title: t('Add my own recipe'), wide: true, a: 'nutrition', body: form, footer: close => [html`<button class="btn quiet" onclick=${close}>${t('Cancel')}</button>`, html`<button class="btn primary" onclick=${e => act(e, async () => {
    const body = { ...v, title: v.title ?? '', prep_minutes: +form.querySelector('[name=prep_minutes]').value || 0, cook_minutes: +form.querySelector('[name=cook_minutes]').value || 0, steps: v.steps.map(s => s.trim()).filter(Boolean),
      ingredients: v.ingredients.filter(i => i.label?.trim()).map(i => ({ label: i.label.trim(), grams: i.grams || 0, amount: i.grams ? `${i.grams} g` : '', food_key: i.food_key ?? null })) };
    if (!body.ingredients.length || !body.steps.length || !body.categories.length) { toast(t('Add at least one ingredient, one step and one meal type.'), { ico: 'alert' }); return; }
    try { const r = await send('POST', '/recipes', body); close(); toast(t('Recipe saved.')); onSaved(r); } catch (err) { showErrors(form, err); }
  })}>${t('Save recipe')}</button>`] });
}
export function askRecipe(onMade) {
  const f = field({ label: t('What would you like to cook?'), name: 'wish', area: true, maxlength: 400, placeholder: t('For example: a quick millet dinner with spinach') });
  modal({ title: t('Create a recipe with AI'), a: 'ai', body: html`<div class="stack">${f}${notice(t('FitNova checks the result against your allergies and food choices, and works out nutrition from the ingredients. Always read the ingredients yourself too.'), { ico: 'shield' })}</div>`,
    footer: close => [html`<button class="btn fill" onclick=${e => act(e, async () => { const wish = f.querySelector('textarea').value.trim(); if (wish.length < 3) { f.querySelector('textarea').focus(); return; } const r = await send('POST', '/recipes/generate', { wish }); close(); onMade(r); })}>${icon('bolt')}${t('Create recipe')}</button>`] });
}
