import { html, live, debounce } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { dish } from '../core/dish.js';
import { t, plural, duration } from '../core/i18n.js';
import { get } from '../core/api.js';
import { cat, cats } from '../core/store.js';
import { choices, empty, head, load, words } from '../core/ui.js';
import { recipeCard, editRecipe, askRecipe, BOOK_AREA } from '../core/recipes-ui.js';
import { go, setQuery } from '../core/router.js';

/** The three books, each drawn as a real cookbook: spine, title plate and a dish on the cover. */
const COVER = { veg: ['round:4:#FFFDF5:leaf', 'bowl:#5E9C57:paneer', 'glass:#FF8C32:none'], protein: ['bowl:#F5E9CF:chicken,corn,tomato,cucumber', 'rice:#F7F3E4:fish,broccoli,lemon', 'fold:#E5B04C:egg,onion,leaf'], plant: ['bowl:#F7F0DC:bean,corn,tomato,avocado', 'jar:#FBF8F0,#B9A2F5:berry,coconut', 'wrap:#EBCF9A:chickpea,carrot,cucumber'] };
const POINTS = { veg: ['South, North, East and West Indian', 'Breakfast to dessert'], protein: ['Egg, chicken and fish', 'With vegetables and whole grains'], plant: ['Fully vegan', 'Millets, sprouts and vegan sweets'] };
const book = (b, open) => html`<button class="book" data-a=${BOOK_AREA[b.id]} aria-pressed=${String(open)} onclick=${() => pickBook(b.id)}><span class="spine" aria-hidden="true"></span><span class="cover"><span class="book-art" aria-hidden="true">${COVER[b.id].map(a => dish(a))}</span><span class="book-title">${t(b.title)}</span><span class="book-text">${t(b.summary)}</span><span class="book-points">${POINTS[b.id].map(p => html`<span>${icon('check')}${t(p)}</span>`)}</span><span class="book-count">${plural(b.count, '{n} recipe', '{n} recipes')}<span class="btn s">${open ? t('Close book') : t('Open book')}</span></span></span></button>`;
let pickBook = () => {};

export default async function recipes({ query }) {
  const f = Object.fromEntries(['q', 'book', 'category', 'cuisine', 'diet', 'max_minutes', 'season', 'ingredient', 'favourite', 'mine', 'fits_me'].map(k => [k, query.get(k) ?? '']));
  f.without = query.getAll('without');
  let shelf = await get('/recipes/books'), more = false;
  const active = () => Object.entries(f).some(([, v]) => (Array.isArray(v) ? v.length : v));
  const qs = () => { const p = new URLSearchParams(Object.entries(f).filter(([k, v]) => k !== 'without' && v)); f.without.forEach(w => p.append('without', w)); return p; };
  const results = live(() => (active() ? load(() => get(`/recipes?${qs()}`), r => (r.items.length ? html`<div class="stack"><p class="on-page" role="status">${plural(r.count, '{n} recipe', '{n} recipes')}</p><div class="grid" style="--min:210px">${r.items.map(x => recipeCard(x))}</div></div>` : empty({ title: t('No recipe matches'), text: t('Remove a filter, or ask AI to create one.'), art: html`<div style="width:120px">${dish('bowl:#F4EEF6:leaf')}</div>`, action: html`<div class="row"><button class="btn" onclick=${clear}>${t('Clear filters')}</button><button class="btn fill" data-a="ai" onclick=${() => askRecipe(r2 => go(`/app/recipes/${r2.slug}`))}>${t('Create a recipe with AI')}</button></div>` }))) : ''));
  const change = () => { setQuery({ ...f, without: '' }); results.update(); };
  const redraw = () => { change(); page.update(); };
  const clear = () => { Object.keys(f).forEach(k => { f[k] = k === 'without' ? [] : ''; }); redraw(); };
  pickBook = id => { f.book = f.book === id ? '' : id; redraw(); if (f.book) document.getElementById('results')?.scrollIntoView({ behavior: 'smooth', block: 'start' }); };
  const select = (label, key, options) => html`<label class="field"><span class="label small">${label}</span><select onchange=${e => { f[key] = e.target.value; change(); }}>${options.map(([k, l]) => html`<option value=${k} selected=${String(k) === String(f[key])}>${l}</option>`)}</select></label>`;
  const quick = () => choices({ multi: true, value: ['favourite', 'mine', 'fits_me'].filter(k => f[k]), options: [['fits_me', t('Fits my food choices'), 'shield'], ['favourite', `${t('Favourites')} (${shelf.favourites})`, 'heart'], ['mine', `${t('My recipes')} (${shelf.mine})`, 'user']], onChange: on => { for (const k of ['favourite', 'mine', 'fits_me']) f[k] = on.includes(k) ? 'true' : ''; change(); } });
  const page = live(() => html`<div class="stack" style="--g:22px" data-a="nutrition">${head({ title: t('FitNova Recipe Library'), text: t('Three cookbooks of everyday food, each recipe with steps, swaps, allergens and nutrition estimates.'), actions: [html`<button class="btn" onclick=${() => editRecipe(r => go(`/app/recipes/${r.slug}`))}>${icon('plus')}${t('Add my own')}</button>`, html`<button class="btn fill" data-a="ai" onclick=${() => askRecipe(r => go(`/app/recipes/${r.slug}`))}>${icon('bolt')}${t('Create with AI')}</button>`] })}
    <div class="books">${shelf.books.map(b => book(b, f.book === b.id))}</div>
    <div id="results" class="stack" style="scroll-margin-top:84px"><div class="searchbar"><span aria-hidden="true">${icon('search')}</span><input type="search" id="recipe-q" value=${f.q} aria-label=${t('Search recipes')} placeholder=${t('Search a dish or ingredient')} oninput=${debounce(e => { f.q = e.target.value.trim(); change(); }, 300)}></div>
      ${(() => { const c = choices({ options: [['', t('All')], ...cats('categories').map(k => [k, cat('categories', k)])], value: f.category, onChange: v => { f.category = v; change(); } }); c.classList.add('scroll'); return c; })()}
      <div class="row">${quick()}<button class="chip" aria-expanded=${String(more)} aria-pressed=${String(more)} onclick=${() => { more = !more; page.update(); }}>${icon('filter')}${t('More filters')}</button>${active() ? html`<button class="link" onclick=${clear}>${t('Clear all')}</button>` : ''}</div>
      ${more ? html`<div class="card"><div class="grid" style="--min:170px">${select(t('Cooking time'), 'max_minutes', [['', t('Any time')], [15, t('Up to {m} minutes', { m: 15 })], [30, t('Up to {m} minutes', { m: 30 })], [45, t('Up to {m} minutes', { m: 45 })], [60, t('Up to {m} minutes', { m: 60 })]])}${select(t('Food choice'), 'diet', [['', t('Any')], ...cats('diets').map(k => [k, cat('diets', k)])])}${select(t('Cuisine'), 'cuisine', [['', t('Any cuisine')], ...cats('cuisines').map(k => [k, cat('cuisines', k)])])}${select(t('Season'), 'season', [['', t('Any season')], ...cats('seasons').map(k => [k, cat('seasons', k)])])}</div>
        <div style="margin-top:16px">${words({ label: t('Has this ingredient'), value: f.ingredient ? [f.ingredient] : [], max: 1, placeholder: t('For example: ragi'), onChange: x => { f.ingredient = x[0] ?? ''; change(); } })}</div>
        <div class="field" style="margin-top:16px"><span class="label">${t('Leave out')}</span>${choices({ multi: true, value: f.without, options: cats('allergens').map(k => [k, cat('allergens', k)]), onChange: x => { f.without = x; change(); } })}</div></div>` : ''}${results}</div>
    ${active() ? '' : html`<div class="split">${shelf.of_the_day ? html`<a class="card tint day-recipe" data-a="challenge" href=${`/app/recipes/${shelf.of_the_day.slug}`}><div>${dish(shelf.of_the_day.art)}</div><div class="stack" style="--g:6px"><span class="muted strong">${t('Recipe of the day')}</span><h2 style="font-size:1.7rem">${shelf.of_the_day.title}</h2><p>${t(shelf.of_the_day.summary)}</p><p class="small">${duration(shelf.of_the_day.minutes)} · ${t(shelf.of_the_day.cuisine)}</p></div></a>` : ''}
      <section class="card"><header><h2>${t('Recently viewed')}</h2></header>${shelf.recent.length ? html`<ul class="list">${shelf.recent.slice(0, 5).map(r => html`<li><a class="row nowrap grow" style="text-decoration:none;color:inherit" href=${`/app/recipes/${r.slug}`}><span style="width:60px">${dish(r.art)}</span><span><b>${r.title}</b><br><span class="small muted">${duration(r.minutes)}</span></span></a></li>`)}</ul>` : html`<p class="muted">${t('Recipes you open will wait for you here.')}</p>`}</section></div>`}</div>`);
  if (active()) more = ['max_minutes', 'cuisine', 'season', 'ingredient', 'diet'].some(k => f[k]) || f.without.length > 0;
  if (more) page.update();
  return page;
}
