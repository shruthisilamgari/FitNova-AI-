import { html, live, clamp, debounce } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { t, num, bytes } from '../core/i18n.js';
import { get, save, send, upload } from '../core/api.js';
import { state } from '../core/store.js';
import { act, card, check, choices, confirm, field, head, modal, oops, toast } from '../core/ui.js';
import { smaller } from '../core/photo.js';

const CATEGORY = { fitness: ['Fitness goal', 'dumbbell', 'main'], activity: ['Activity', 'steps', 'move'], sport: ['Favourite sport', 'ball', 'challenge'], food: ['Food inspiration', 'bowl', 'move'], habit: ['Habit', 'calendar', 'nutrition'], travel: ['Travel and outdoors', 'tree', 'nutrition'], wellness: ['Wellness', 'heart', 'wellness'] };
const BACKGROUND = { peach: 'Peach', mint: 'Mint', sky: 'Sky', lilac: 'Lilac', mango: 'Mango', pink: 'Pink' };

export default async function vision() {
  let d = await get('/vision');
  const keep = (c, changes) => save('PATCH', `/vision/cards/${c.id}`, changes, t('Vision board card')).catch(oops);
  const top = () => Math.max(0, ...d.cards.map(c => c.z));

  /* Drag with mouse, finger or pen; arrow keys move the focused card. Positions are shares of the board, so every screen shows the same layout. */
  function drag(e, c, el) {
    if (e.button || e.target.closest('button')) return;
    const board = el.parentElement.getBoundingClientRect(), box = el.getBoundingClientRect(), dx = e.clientX - box.left, dy = e.clientY - box.top;
    let moved = false;
    el.setPointerCapture(e.pointerId);
    c.z = top() + 1; el.style.zIndex = c.z;
    const move = m => {
      if (!moved && Math.hypot(m.clientX - e.clientX, m.clientY - e.clientY) < 5) return;
      moved = true; el.classList.add('drag');
      c.x = clamp((m.clientX - dx - board.left) / board.width * 100, 0, 95 - Math.min(30, c.w / 2)); c.y = clamp((m.clientY - dy - board.top) / board.height * 100, 0, 88);
      place(el, c);
    };
    const end = () => { el.removeEventListener('pointermove', move); el.classList.remove('drag'); if (moved) keep(c, { x: c.x, y: c.y, z: c.z }); else edit(c); };
    el.addEventListener('pointermove', move);
    el.addEventListener('pointerup', end, { once: true });
    el.addEventListener('pointercancel', () => { el.removeEventListener('pointermove', move); el.classList.remove('drag'); }, { once: true });
  }
  const place = (el, c) => { el.style.left = `min(${c.x}%, 100% - 120px)`; el.style.top = `${c.y}%`; el.style.width = `${c.w}%`; el.style.zIndex = c.z; };
  const settle = debounce(c => keep(c, { x: c.x, y: c.y }), 500);
  function keys(e, c, el) {
    const step = { ArrowLeft: [-2, 0], ArrowRight: [2, 0], ArrowUp: [0, -2], ArrowDown: [0, 2] }[e.key];
    if (step) { e.preventDefault(); c.x = clamp(c.x + step[0], 0, 90); c.y = clamp(c.y + step[1], 0, 88); place(el, c); settle(c); } else if (e.key === 'Enter' && e.target === el) edit(c);
  }
  const tile = c => {
    const [label, ico, a] = CATEGORY[c.category];
    const el = html`<div class=${`pin ${c.kind} ${c.done ? 'done' : ''}`} data-a=${a} tabindex="0" role="group" aria-label=${`${t(label)}: ${c.text || t('Picture')}. ${t('Arrow keys move it, Enter opens it.')}`}>${c.kind === 'image' ? html`<img src=${`/api/uploads/${c.upload_id}/file`} alt=${c.text || t('Picture')} draggable="false" loading="lazy">${c.text ? html`<p>${c.text}</p>` : ''}` : html`<span class="pin-tag">${icon(c.done ? 'check' : ico)}${t(label)}</span><p>${c.text}</p>`}</div>`;
    place(el, c);
    el.addEventListener('pointerdown', e => drag(e, c, el));
    el.addEventListener('keydown', e => keys(e, c, el));
    return el;
  };
  function edit(c) {
    const f = field({ label: c.kind === 'image' ? t('Caption (optional)') : t('Words'), name: 'text', area: true, maxlength: 400, value: c.text });
    let category = c.category, w = c.w;
    modal({ title: t('Edit card'), a: 'ai', body: html`<div class="stack" style="--g:18px">${f}<div class="field"><span class="label">${t('Category')}</span>${choices({ options: Object.entries(CATEGORY).map(([k, [l, i, a]]) => [k, t(l), i, a]), value: category, onChange: v => { category = v; } })}</div><label class="field"><span class="label">${t('Size')}</span><input type="range" min="14" max="60" value=${w} oninput=${e => { w = +e.target.value; }}></label>${c.kind === 'goal' ? check(t('I have done this'), { checked: c.done, onchange: e => { c.done = e.target.checked; } }) : ''}</div>`,
      footer: close => [html`<button class="btn quiet danger" onclick=${async e => { if (await confirm({ title: t('Remove this card?'), text: c.kind === 'image' ? t('The picture stays in your uploads until you delete it there.') : c.text, action: t('Remove'), danger: true })) act(e, async () => { await send('DELETE', `/vision/cards/${c.id}`); d.cards = d.cards.filter(x => x !== c); page.update(); close(); }); }}>${icon('trash')}${t('Remove')}</button>`, html`<button class="btn primary" onclick=${e => act(e, async () => { const text = f.querySelector('textarea').value.trim(); if (!text && c.kind !== 'image') return; Object.assign(c, { text, category, w }); await keep(c, { text, category, w, done: c.done }); page.update(); close(); })}>${t('Save')}</button>`] });
  }
  const spot = () => { const n = d.cards.length; return { x: 4 + (n * 23) % 66, y: 5 + (n * 17) % 62 }; };
  function add(kind) {
    let category = 'fitness', file = null, agreed = false;
    const f = field({ label: kind === 'image' ? t('Caption (optional)') : kind === 'goal' ? t('My goal') : t('My note'), name: 'text', area: true, maxlength: 400, placeholder: kind === 'goal' ? t('For example: run 5 km in the park') : '' });
    const pick = live(() => html`<div class="stack"><label class="btn" tabindex="0">${icon('image')}${file ? file.name : t('Choose a picture')}<input type="file" accept="image/*" class="sr" tabindex="-1" onchange=${e => { file = e.target.files[0] ?? null; pick.update(); }}></label>${file ? html`<img src=${URL.createObjectURL(file)} alt="" style="max-height:200px;border-radius:18px">` : ''}${check(t('Store this picture privately in my account. I can delete it at any time.'), { checked: agreed, onchange: e => { agreed = e.target.checked; } })}<p class="small muted">${t('Pictures are for inspiration. FitNova never analyses bodies in them.')}</p></div>`);
    modal({ title: { goal: t('Add a goal'), note: t('Add a note'), image: t('Add a picture') }[kind], a: 'ai', body: html`<div class="stack" style="--g:18px">${kind === 'image' ? pick : ''}${f}<div class="field"><span class="label">${t('Category')}</span>${choices({ options: Object.entries(CATEGORY).map(([k, [l, i, a]]) => [k, t(l), i, a]), value: category, onChange: v => { category = v; } })}</div></div>`,
      footer: close => [html`<button class="btn primary" onclick=${e => act(e, async () => {
        const text = f.querySelector('textarea').value.trim();
        let upload_id = null;
        if (kind === 'image') {
          if (!file || !agreed) { toast(file ? t('Please tick the box first.') : t('Choose a picture first.'), { ico: 'info' }); return; }
          const form = new FormData(); form.append('file', await smaller(file)); form.append('purpose', 'vision'); form.append('consent', 'true');
          upload_id = (await upload('/uploads', form)).id;
        } else if (!text) { f.querySelector('textarea').focus(); return; }
        d.cards.push(await send('POST', '/vision/cards', { kind, category, text, upload_id, w: innerWidth < 760 ? 42 : 24, ...spot() })); page.update(); close();
      })}>${t('Add to board')}</button>`] });
  }
  const journey = () => { const b = d.journey_basis; return card(t('Where steady weeks could lead'), html`<div class="stack"><div class="grid" style="--min:min(100%,300px)">${d.journey.map((j, i) => html`<div class="card tint journey" data-a=${i ? 'ai' : 'move'}><h3>${t('In {n} months', { n: num(j.months) })}</h3><ul>${[['dumbbell', num(j.sessions), t('workouts')], ['clock', num(Math.round(j.minutes / 60)), t('hours of movement')], ['book', num(j.recipes), t('new recipes tried')], ['star', num(j.new_skills), t('new skills, such as a yoga pose')], ['calendar', num(j.months * 4), t('weekly reviews to look back on')]].map(([ico, n, l]) => html`<li>${icon(ico)}<span><b class="num">${n}</b> ${l}</span></li>`)}</ul></div>`)}</div>
    <p class="small muted">${b.from_history ? t('An illustration, not a promise: {a} sessions a week of {b} minutes, at the {c}% you have finished lately.', { a: num(b.per_week), b: num(b.minutes), c: num(b.share) }) : t('An illustration, not a promise: {a} sessions a week of {b} minutes, if you finish about {c}% of them.', { a: num(b.per_week), b: num(b.minutes), c: num(b.share) })} ${t('It says nothing about weight or looks, because nobody can promise those.')}</p></div>`); };
  const setBoard = changes => act(null, async () => { Object.assign(d, await send('PATCH', '/vision', changes)); page.update(); });
  const page = live(() => html`<div class="stack" style="--g:16px" data-a="ai">${head({ title: t('Vision Board'), text: t('One year, your way. Drag cards where you like them; they save as you go.') })}
    <div class="row between"><input class="board-title" aria-label=${t('Board title')} maxlength="80" value=${d.title} onchange=${e => e.target.value.trim() && setBoard({ title: e.target.value.trim() })}><div class="swatches" role="group" aria-label=${t('Background')}>${Object.entries(BACKGROUND).map(([k, l]) => html`<button class=${`sw ${k}`} aria-label=${t(l)} aria-pressed=${String(d.background === k)} data-f=${k} onclick=${() => setBoard({ background: k })}></button>`)}</div></div>
    <div class=${`board ${d.background}`}>${d.cards.map(tile)}${d.cards.length ? '' : html`<div class="board-empty"><h2>${t('What would make this year feel good?')}</h2><p>${t('Start with one goal, one picture or a few words.')}</p></div>`}</div>
    <div class="row"><button class="btn primary" onclick=${() => add('goal')}>${icon('target')}${t('Add a goal')}</button><button class="btn" onclick=${() => add('image')}>${icon('image')}${t('Add a picture')}</button><button class="btn" onclick=${() => add('note')}>${icon('text')}${t('Add a note')}</button><span class="small on-page end">${t('Pictures up to {size}', { size: bytes(state.me.limits.file_bytes) })}</span></div>
    ${journey()}</div>`);
  return page;
}
