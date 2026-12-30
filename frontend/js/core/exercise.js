/** How an exercise is explained: shared by the library, the workout page and the guided session. */
import { html, mount } from './dom.js';
import { icon } from './icons.js';
import { figure } from './figure.js';
import { t, num, language, duration } from './i18n.js';
import { get, send } from './api.js';
import { cat, state } from './store.js';
import { act, load, modal, notice, oops } from './ui.js';
import { player } from './player.js';
import { KIND_AREA } from './areas.js';
export { KIND_AREA };

export const LEVEL = { 1: 'Beginner', 2: 'Intermediate', 3: 'Advanced##level' };
export const dose = i => {
  const n = num(i.amount), sets = i.sets > 1 ? `${num(i.sets)} × ` : '';
  const text = { reps: t('{n} times', { n }), each: t('{n} each side', { n }), secs: i.amount >= 90 && i.amount % 60 === 0 ? duration(i.amount / 60) : t('{n} seconds', { n }), breaths: t('{n} breaths', { n }), mins: duration(i.amount) };
  return sets + (text[i.exercise.measure] ?? n);
};
const list = (title, items, a, ico) => (items?.length ? html`<section data-a=${a}><h3 class="row tight">${icon(ico)}${title}</h3><ul class="points">${items.map(x => html`<li>${t(x)}</li>`)}</ul></section>` : '');

/** Offers a machine translation of library content when the app is not in English. */
export function translateBar(kind, slug, onParts) {
  if (language() === 'en') return '';
  const box = html`<div class="row" data-a="ai"></div>`;
  const offer = () => mount(box, html`<button class="btn s" onclick=${e => act(e, async () => {
    const r = await send('POST', '/ai/translate', { kind, slug });
    onParts(r.parts);
    mount(box, html`<span class="tag">${icon('globe')}${t('Translated by AI. Check amounts against the original.')}</span><button class="link small" onclick=${() => { onParts(null); offer(); }}>${t('Show original')}</button>`);
  })}>${icon('globe')}${t('Translate this page')}</button>`);
  offer();
  return box;
}

export function guide(e, { big = true } = {}) {
  const body = parts => {
    const x = { ...e, ...(parts ?? {}) };
    return html`<div class="stack" style="--g:20px"><p class="lead">${t(x.summary)}</p>${list(t('Benefits'), x.benefits, 'move', 'star')}
      <section><h3>${t('Starting position')}</h3><p>${t(x.start)}</p></section>
      <section><h3>${t('Step by step')}</h3><ol class="steps">${x.steps.map(s => html`<li>${t(s)}</li>`)}</ol></section>
      <div class="breath-pair"><div class="card tint" data-a="nutrition"><h3>${t('Breathe in')}</h3><p>${t(x.inhale)}</p></div><div class="card tint" data-a="wellness"><h3>${t('Breathe out')}</h3><p>${t(x.exhale)}</p></div></div>
      <div class="grid" style="--min:240px">${list(t('Correct posture'), x.cues, 'move', 'check')}${list(t('Common mistakes'), x.mistakes, 'main', 'alert')}</div>
      <div class="grid" style="--min:240px"><section data-a="challenge"><h3 class="row tight">${icon('down')}${t('Easier')}</h3><p>${t(x.easier)}</p></section><section data-a="ai"><h3 class="row tight">${icon('up')}${t('Harder')}</h3><p>${t(x.harder)}</p></section></div>
      ${notice(html`<b>${t('Stay safe.')}</b> ${t(x.safety)}`, { ico: 'shield', a: 'wellness' })}</div>`;
  };
  const content = html`<div></div>`;
  mount(content, body(null));
  return html`<div class="stack">${big && e.video ? player(e) : big ? html`<div class="stage" data-a=${KIND_AREA[e.kind]}>${figure(e.slug, { label: t('Animated drawing of {name}', { name: t(e.name) }) })}</div>` : ''}${t(e.summary) === e.summary ? translateBar('exercise', e.slug, p => mount(content, body(p))) : ''}${content}</div>`;
}
export function openGuide(slug, name) {
  modal({ title: name, wide: true, a: 'move', body: load(() => get(`/exercises/${slug}`), e => guide(e)), footer: close => [html`<a class="btn" href=${`/app/workouts/${slug}`}>${t('Open full page')}</a>`, html`<button class="btn primary" onclick=${close}>${t('Got it')}</button>`] });
}
export const meta = e => [cat('kinds', e.kind), t(LEVEL[e.level]), e.equipment.length ? e.equipment.map(x => cat('equipment', x)).join(', ') : t('No equipment')].join(' · ');
export { oops, state };
