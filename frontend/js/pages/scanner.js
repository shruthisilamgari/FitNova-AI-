import { html, live } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { dish } from '../core/dish.js';
import { t, num, listOf } from '../core/i18n.js';
import { send, upload } from '../core/api.js';
import { state, cat, cats, loadMe } from '../core/store.js';
import { act, check, choices, demoTag, head, meter, notice, petal, toast, askUpgrade } from '../core/ui.js';
import { go } from '../core/router.js';
import { smaller } from '../core/photo.js';

const SURE = { high: ['Fairly sure', 'move'], medium: ['Not certain', 'challenge'], low: ['A guess', 'main'] };
/** What a result looks like. It is drawn, labelled as a sample, and can never be saved. */
const SAMPLE = { items: [{ name: 'Vegetable pulao', ingredients: ['Rice', 'Carrot', 'Green peas'], grams_low: 160, grams_high: 260, confidence: 'high', low: { kcal: 210, protein: 5 }, high: { kcal: 340, protein: 8 } }, { name: 'Cucumber raita', ingredients: ['Curd', 'Cucumber'], grams_low: 60, grams_high: 120, confidence: 'medium', low: { kcal: 35, protein: 2 }, high: { kcal: 70, protein: 4 } }], unsure_about: ['How much oil or ghee was used'], goes_well_with: ['A bowl of dal for protein', 'A piece of seasonal fruit'] };

export default function scanner({ onLeave }) {
  let file = null, url = '', keep = false, agreed = false, result = null, uploadId = null, slot = 'lunch', stage = '', progress = 0;
  const ready = !!state.meta.ai.vision, minor = state.me.is_minor, allowed = state.me.limits.photo > 0;
  const clear = () => { if (url) URL.revokeObjectURL(url); file = null; url = ''; result = null; uploadId = null; agreed = false; stage = ''; };
  onLeave(() => { if (url) URL.revokeObjectURL(url); if (uploadId && !keep) send('DELETE', `/uploads/${uploadId}`).catch(() => {}); });
  const choose = f => { if (!f) return; clear(); file = f; url = URL.createObjectURL(f); page.update(); };
  const scan = e => act(e, async () => {
    if (!agreed) { toast(t('Please tick the box first.'), { ico: 'info' }); return; }
    try {
      stage = t('Sending your photo'); page.update();
      const f = new FormData(); f.append('file', await smaller(file)); f.append('purpose', 'meal'); f.append('consent', 'true');
      uploadId = (await upload('/uploads', f, p => { progress = p; page.querySelector('.scan-bar i')?.style.setProperty('width', `${p * 100}%`); })).id;
      stage = t('Looking at your plate'); page.update();
      result = await send('POST', '/ai/scan', { upload_id: uploadId });
      result.items = result.items.map(i => ({ ...i, use: true, share: .5 }));
      await loadMe();
    } catch (err) { if (uploadId) { send('DELETE', `/uploads/${uploadId}`).catch(() => {}); uploadId = null; } throw err; } finally { stage = ''; page.update(); }
  });
  const between = (a, b, s) => a + (b - a) * s;
  const range = i => (i.low?.kcal != null ? t('about {a} to {b} kcal', { a: num(i.low.kcal), b: num(i.high.kcal) }) : '');
  const row = (i, demo) => html`<li class="stack" style="--g:8px;display:flex;align-items:stretch"><div class="row nowrap top">${demo ? '' : html`<label class="check" style="padding:0"><input type="checkbox" checked=${i.use} onchange=${e => { i.use = e.target.checked; }}><span class="sr">${t('Include {name}', { name: i.name })}</span></label>`}<div class="grow">${demo ? html`<b>${t(i.name)}</b>` : html`<input aria-label=${t('Food name')} value=${i.name} maxlength="160" oninput=${e => { i.name = e.target.value; }}>`}<p class="small muted" style="margin-top:4px">${listOf(i.ingredients.map(x => t(x)))}</p></div><span class="tag" data-a=${SURE[i.confidence][1]}>${t(SURE[i.confidence][0])}</span></div>
    <p class="small">${t('Roughly {a} to {b} g', { a: num(i.grams_low), b: num(i.grams_high) })}${range(i) ? ` · ${range(i)}` : ''}</p>
    ${demo ? '' : html`<label class="small">${t('My portion was')}<input type="range" min="0" max="1" step="0.1" value=${i.share} oninput=${e => { i.share = +e.target.value; e.target.nextElementSibling.textContent = `${num(between(i.grams_low, i.grams_high, i.share))} g`; }}><output class="strong">${num(between(i.grams_low, i.grams_high, i.share))} g</output></label>`}</li>`;
  const outcome = (r, demo = false) => html`<div class="stack"><ul class="list">${r.items.map(i => row(i, demo))}</ul>
    ${r.allergens?.length ? notice(t('This may contain {items}, which your profile avoids.', { items: listOf(r.allergens.map(a => cat('allergens', a))) }), { ico: 'alert', a: 'main' }) : ''}
    ${r.unsure_about?.length ? notice(html`<b>${t('What a photo cannot show')}</b><ul class="points">${r.unsure_about.map(x => html`<li>${t(x)}</li>`)}</ul>`, { a: 'challenge' }) : ''}${r.goes_well_with?.length ? notice(html`<b>${t('Goes well with')}</b><ul class="points">${r.goes_well_with.map(x => html`<li>${t(x)}</li>`)}</ul>`, { ico: 'leaf', a: 'move' }) : ''}</div>`;
  const store = e => act(e, async () => {
    const list = result.items.filter(i => i.use && i.name.trim());
    if (!list.length) { toast(t('Tick at least one food.'), { ico: 'info' }); return; }
    for (const i of list) await send('POST', '/meals', { slot, title: i.name.trim(), source: 'photo', upload_id: keep ? uploadId : null, note: `${Math.round(between(i.grams_low, i.grams_high, i.share))} g`, estimate: i.low ? Object.fromEntries(['kcal', 'protein', 'carbs', 'fat', 'fibre'].filter(k => i.low[k] != null).map(k => [k, between(i.low[k], i.high[k], i.share)])) : null });
    if (!keep && uploadId) await send('DELETE', `/uploads/${uploadId}`).catch(() => {});
    uploadId = null; clear(); page.update();
    toast(t('Added to your meal log.'), { action: t('Open'), onAction: () => go('/app/meals') });
  });
  const pick = () => html`<div class="drop" ondragover=${e => e.preventDefault()} ondrop=${e => { e.preventDefault(); choose(e.dataTransfer.files[0]); }}><div style="width:150px">${dish('rice:#F7F3E4:peas,carrot,leaf')}</div><h2>${t('What is on your plate?')}</h2><p class="muted">${t('Take a photo from above, in good light.')}</p><div class="row" style="justify-content:center"><label class="btn primary" tabindex="0">${icon('camera')}${t('Take a photo')}<input type="file" accept="image/*" capture="environment" class="sr" tabindex="-1" onchange=${e => choose(e.target.files[0])}></label><label class="btn" tabindex="0">${icon('image')}${t('Choose a photo')}<input type="file" accept="image/jpeg,image/png,image/webp,image/heic" class="sr" tabindex="-1" onchange=${e => choose(e.target.files[0])}></label></div></div>`;
  const chosen = () => html`<div class="stack"><img class="plate-photo" src=${url} alt=${t('Your meal photo')}>
    ${stage ? html`<div class="scan-bar" role="status"><b>${stage}…</b><div class="meter"><i style=${`width:${progress * 100}%`}></i></div></div>` : result ? '' : html`${check(t('Send this photo to {provider} to be studied.', { provider: state.meta.ai.vision.split('/')[0] }), { checked: agreed, onchange: e => { agreed = e.target.checked; } })}<label class="check"><input type="checkbox" checked=${keep} onchange=${e => { keep = e.target.checked; }}><span>${t('Keep the photo with my meal log')}<br><span class="small muted">${t('Otherwise FitNova deletes it when you are done.')}</span></span></label><div class="row"><button class="btn primary" onclick=${scan}>${icon('scan')}${t('Look at my plate')}</button><button class="btn quiet" onclick=${() => { clear(); page.update(); }}>${t('Another photo')}</button></div>`}</div>`;
  const page = live(() => html`<div class="stack" style="--g:18px" data-a="ai">${head({ title: t('Food Scanner'), text: minor ? t('See what might be on your plate, and what could go well with it.') : t('A careful guess at what is on your plate. A photo can never show exact amounts, so you get ranges.') })}
    ${!ready ? html`<div class="split even"><section class="card stack">${petal('scan', { a: 'ai', size: 64 })}<h2>${t('Photo reading is not connected yet')}</h2><p>${t('This needs an AI model that can read pictures. Whoever runs this FitNova server can add a Gemini, Groq or OpenRouter key, or a vision model in Ollama.')}</p><div class="row"><a class="btn primary" href="/app/meals">${icon('plus')}${t('Log a meal by hand')}</a></div></section><section class="card"><header><h2>${t('What a result looks like')}</h2>${demoTag()}</header><div style="width:170px;margin:0 auto 10px">${dish('rice:#F7F3E4:peas,carrot,leaf')}</div>${outcome(minor ? { ...SAMPLE, items: SAMPLE.items.map(({ low: _l, high: _h, ...i }) => i) } : SAMPLE, true)}<p class="small muted" style="margin-top:10px">${t('This is a sample, not a reading of a real photo.')}</p></section></div>`
      : !allowed ? html`<section class="card stack">${petal('star', { a: 'challenge', size: 64 })}<h2>${t('Part of the {plan}', { plan: t('Advanced Plan') })}</h2><p>${t('Photo recognition is part of the Advanced Plan.')}</p><button class="btn primary" style="align-self:flex-start" onclick=${() => askUpgrade({ plan: 'advanced', message: 'This is part of the Advanced plan.' })}>${t('Compare plans')}</button></section>`
        : html`<div class="split even"><section class="card">${file ? chosen() : pick()}</section><section class="card">${result ? (result.is_food ? html`<header><h2>${t('What it might be')}</h2></header>${outcome(result)}<div class="stack" style="margin-top:18px"><div class="field"><span class="label">${t('Meal')}</span>${choices({ options: [...cats('slots').map(k => [k, cat('slots', k)]), ['drink', t('Drinks')]], value: slot, onChange: v => { slot = v; } })}</div><div class="row"><button class="btn primary" onclick=${store}>${t('Save to my log')}</button><button class="btn quiet" onclick=${() => { if (uploadId) send('DELETE', `/uploads/${uploadId}`).catch(() => {}); clear(); page.update(); }}>${t('Discard')}</button></div></div>` : html`<h2>${t('No food found in this photo')}</h2><p class="muted" style="margin-top:8px">${t('Try again from above, with the plate filling the picture.')}</p>`) : html`<div class="stack"><h2>${t('How it works')}</h2><ol class="steps"><li><span>${t('Your photo is shrunk and its location data removed.')}</span></li><li><span>${t('The AI names likely foods and guesses a range of amounts.')}</span></li><li><span>${t('You correct anything, then decide what to save.')}</span></li></ol><p class="small muted">${t('{a} of {b} scans used today', { a: num(state.me.used.photo), b: num(state.me.limits.photo) })}</p>${meter(state.me.used.photo / Math.max(1, state.me.limits.photo), t('Scans used today'))}</div>`}</section></div>`}</div>`);
  return page;
}
