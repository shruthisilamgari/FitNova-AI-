import { html, mount, live, uid } from './dom.js';
import { icon } from './icons.js';
import { t, num } from './i18n.js';
import { message } from './api.js';
import { go } from './router.js';
import { bloom } from './bloom.js';

/* ---- messages ---- */
let toasts;
export function toast(text, { ico = 'check', action, onAction, ms = 4200 } = {}) {
  toasts ??= html`<div class="toasts" popover="manual" role="status" aria-live="polite"></div>`;
  if (!toasts.isConnected) document.body.append(toasts);
  const el = html`<div class="toast">${icon(ico)}<span class="grow">${text}</span>${action ? html`<button onclick=${() => { el.remove(); onAction(); }}>${action}</button>` : ''}</div>`;
  toasts.append(el);
  while (toasts.children.length > 3) toasts.firstChild.remove();
  try { toasts.hidePopover(); } catch { /* was closed */ }
  toasts.showPopover?.();  // the top layer keeps messages above open dialogs
  setTimeout(() => { el.remove(); if (!toasts.children.length) toasts.hidePopover?.(); }, action ? 7000 : ms);
}
export const oops = e => {
  if (e?.code === 'plan_required') return askUpgrade(e);
  if (e?.code === 'guardian_needed') return toast(t('A parent or guardian needs to approve this first. See your profile.'), { ico: 'shield', action: t('Open'), onAction: () => go('/app/profile') });
  console.warn(e);
  toast(message(e), { ico: e?.code === 'offline' ? 'offline' : 'alert' });
};
/** Runs work behind a button: shows it is busy, blocks double clicks, and reports a failure. */
export async function act(button, work) {
  const b = button?.currentTarget ?? button;
  if (b?.getAttribute?.('aria-busy') === 'true') return undefined;
  b?.setAttribute?.('aria-busy', 'true');
  try { return await work(); } catch (e) { oops(e); return undefined; } finally { b?.removeAttribute?.('aria-busy'); }
}

/* ---- dialogs ---- */
export function modal({ title, body, footer, wide = false, a = 'main', onClose }) {
  const id = uid();
  const d = html`<dialog class=${wide ? 'wide' : ''} data-a=${a} aria-labelledby=${id} onclick=${e => { if (e.target === d) close(); }} onclose=${() => { d.remove(); onClose?.(); }}>
    <header><h2 id=${id}>${title}</h2><button class="icon-btn" aria-label=${t('Close')} onclick=${() => close()}>${icon('x')}</button></header><div class="body"></div></dialog>`;
  const close = () => d.open && d.close();
  const box = d.querySelector('.body');
  box.append(typeof body === 'function' ? body(close) : body);
  if (footer) d.append(html`<footer>${footer(close)}</footer>`);
  document.body.append(d);
  d.showModal();
  return { close, el: d, body: box };
}
export function confirm({ title, text, action, danger = false, a }) {
  return new Promise(ok => {
    let yes = false;
    modal({ title, a, body: html`<p>${text}</p>`, onClose: () => ok(yes), footer: close => [
      html`<button class="btn quiet" onclick=${close}>${t('Cancel')}</button>`,
      html`<button class=${`btn ${danger ? 'danger' : 'primary'}`} onclick=${() => { yes = true; close(); }}>${action}</button>`] });
  });
}
export function askUpgrade(e) {
  const plan = e.plan === 'premium' ? t('Premium Plan') : t('Advanced Plan');
  modal({ title: t('Part of the {plan}', { plan }), a: 'challenge', body: html`<div class="row nowrap top" style="--g:16px"><span class="petal" style="--s:56px">${icon('star')}</span><p>${message(e)}</p></div>`,
    footer: close => [html`<button class="btn quiet" onclick=${close}>${t('Not now')}</button>`, html`<button class="btn primary" onclick=${() => { close(); go('/app/plans'); }}>${t('Compare plans')}</button>`] });
}

/* ---- form pieces ---- */
export function field({ label, name, type = 'text', value = '', hint, error, area, options, ...rest }) {
  const id = `f-${name}-${uid().slice(0, 5)}`, described = [hint && `${id}-h`, `${id}-e`].filter(Boolean).join(' ');
  const el = html`<div class="field" data-field=${name}><label for=${id}>${label}</label></div>`;
  const input = document.createElement(options ? 'select' : area ? 'textarea' : 'input');
  if (!options && !area) input.type = type;
  Object.assign(input, { id, name });
  input.setAttribute('aria-describedby', described);
  for (const [k, v] of Object.entries(rest)) {
    if (k.startsWith('on')) input.addEventListener(k.slice(2), v);
    else if (v === true) input.setAttribute(k, '');
    else if (v !== false && v != null) input.setAttribute(k, v);
  }
  if (options) for (const [v, l] of options) input.append(new Option(l, v, false, String(v) === String(value)));
  else input.value = value ?? '';
  el.append(input);
  if (type === 'password') {
    const eye = html`<button type="button" class="link small" style="align-self:flex-start" onclick=${() => { const on = input.type === 'password'; input.type = on ? 'text' : 'password'; eye.textContent = on ? t('Hide password') : t('Show password'); }}>${t('Show password')}</button>`;
    el.append(eye);
  }
  if (hint) el.append(html`<span class="hint" id=${`${id}-h`}>${hint}</span>`);
  el.append(html`<span class="error" id=${`${id}-e`} aria-live="polite">${error ?? ''}</span>`);
  return el;
}
/** Puts the server's field messages next to the matching inputs and focuses the first one. */
export function showErrors(form, e) {
  form.querySelectorAll('.error').forEach(x => { x.textContent = ''; });
  form.querySelectorAll('[aria-invalid]').forEach(x => x.removeAttribute('aria-invalid'));
  let first = null;
  for (const [name, text] of Object.entries(e.fields ?? {})) {
    const f = form.querySelector(`[data-field="${name}"]`);
    if (!f) continue;
    f.querySelector('.error').textContent = t(text);
    const input = f.querySelector('input,select,textarea');
    input?.setAttribute('aria-invalid', 'true');
    first ??= input;
  }
  if (first) first.focus(); else oops(e);
}
export const values = form => Object.fromEntries(new FormData(form));
export const check = (label, { checked = false, name, onchange, required } = {}) => html`<label class="check"><input type="checkbox" name=${name} checked=${checked} required=${required} onchange=${onchange}><span>${label}</span></label>`;
export const toggle = (label, checked, onchange, hint) => html`<label class="switch"><span><span class="strong">${label}</span>${hint ? html`<br><span class="small muted">${hint}</span>` : ''}</span><input type="checkbox" role="switch" checked=${checked} onchange=${e => onchange(e.target.checked, e.target)}></label>`;

/** Buttons for choosing one or several options. options: [[key, label, iconName?, colour?]] */
export function choices({ options, value, multi = false, onChange, style = 'chips' }) {
  let v = multi ? new Set(value ?? []) : value;
  const on = k => (multi ? v.has(k) : v === k);
  return live(() => options.map(([k, text, ico, a]) => html`<button type="button" class=${style === 'chips' ? 'chip' : ''} data-f=${String(k)} data-a=${a} aria-pressed=${String(on(k))} onclick=${function () {
    if (multi) { if (v.has(k)) v.delete(k); else v.add(k); } else v = k;
    this.parentNode.update();
    onChange(multi ? [...v] : v);
  }}>${ico ? (style === 'pick' ? html`<span class="petal">${icon(ico)}</span>` : icon(ico)) : ''}${text}</button>`), 'div', style);
}
export function seg(options, value, onChange, label) {
  const el = choices({ options, value, onChange, style: 'seg' });
  el.setAttribute('role', 'group');
  if (label) el.setAttribute('aria-label', label);
  return el;
}
export function stepper({ value, min, max, step = 1, show = v => num(v), onChange, label }) {
  let v = value;
  const el = live(() => html`<button type="button" class="icon-btn s" data-f="-" aria-label=${t('Less')} disabled=${v <= min} onclick=${() => set(v - step)}>${icon('minus')}</button><output class="num" aria-live="polite">${show(v)}</output><button type="button" class="icon-btn s" data-f="+" aria-label=${t('More')} disabled=${v >= max} onclick=${() => set(v + step)}>${icon('plus')}</button>`, 'div', 'stepper');
  const set = n => { v = Math.min(max, Math.max(min, n)); el.update(); onChange(v); };
  el.setAttribute('role', 'group');
  if (label) el.setAttribute('aria-label', label);
  return el;
}
/** Free words such as disliked foods: type and press Enter, or tap to remove. */
export function words({ label, value, hint, placeholder, onChange, max = 30 }) {
  let list = [...(value ?? [])];
  const box = live(() => list.map(w => html`<button type="button" class="chip" aria-pressed="true" aria-label=${t('Remove {name}', { name: w })} onclick=${() => { list = list.filter(x => x !== w); done(); }}>${w}${icon('x')}</button>`), 'div', 'chips');
  const done = () => { box.update(); onChange(list); };
  const add = input => {
    for (const w of input.value.split(',').map(x => x.trim().toLowerCase()).filter(Boolean)) if (!list.includes(w) && list.length < max) list.push(w.slice(0, 60));
    input.value = '';
    done();
  };
  const el = field({ label, name: 'words', hint, placeholder, maxlength: 60, onkeydown: e => { if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); add(e.target); } }, onblur: e => { if (e.target.value.trim()) add(e.target); } });
  el.append(box);
  return el;
}

/* ---- page pieces ---- */
export const head = ({ title, text, actions }) => html`<header class="page-head"><div class="grow"><h1 tabindex="-1">${title}</h1>${text ? html`<p class="on-page">${text}</p>` : ''}</div>${actions ? html`<div class="row">${actions}</div>` : ''}</header>`;
export const card = (title, body, { a, actions, cls = '' } = {}) => html`<section class=${`card ${cls}`} data-a=${a}>${title ? html`<header><h2>${title}</h2>${actions ?? ''}</header>` : ''}${body}</section>`;
export const petal = (ico, { a, soft = false, size } = {}) => html`<span class=${`petal ${soft ? 'soft' : ''}`} data-a=${a} style=${size ? `--s:${size}px` : null}>${icon(ico)}</span>`;
export const empty = ({ title, text, action, art }) => html`<div class="empty">${art ?? html`<div class="mini-bloom">${bloom({ values: {} })}</div>`}<h3>${title}</h3>${text ? html`<p>${text}</p>` : ''}${action ?? ''}</div>`;
export const notice = (text, { ico = 'info', a = 'ai', action } = {}) => html`<div class="notice" data-a=${a}>${icon(ico)}<div class="grow">${text}${action ? html`<div>${action}</div>` : ''}</div></div>`;
export const meter = (share, label) => html`<div class="meter" role="img" aria-label=${label}><i style=${`width:${Math.round(Math.min(1, share) * 100)}%`}></i></div>`;
export const loading = (n = 3) => html`<div class="stack" aria-busy="true" aria-label=${t('Loading')}>${Array.from({ length: n }, () => html`<div class="skeleton"></div>`)}</div>`;
/** Loads data into a box, showing progress, then the content or a clear problem with a retry button. */
export function load(fetcher, render, lines = 2) {
  const box = document.createElement('div');
  box.reload = async (quiet = false) => {
    if (!quiet) mount(box, loading(lines));
    try { mount(box, render(await fetcher(), box)); } catch (e) { mount(box, problem(e, () => box.reload())); }
  };
  box.reload();
  return box;
}
export function problem(e, retry) {
  if (e.code === 'plan_required') return empty({ title: t('Part of the {plan}', { plan: e.plan === 'premium' ? t('Premium Plan') : t('Advanced Plan') }), text: message(e), art: petal('star', { a: 'challenge', size: 64 }), action: html`<a class="btn primary" href="/app/plans">${t('Compare plans')}</a>` });
  if (e.code === 'guardian_needed') return empty({ title: t('Waiting for a parent or guardian'), text: message(e), art: petal('shield', { a: 'wellness', size: 64 }), action: html`<a class="btn" href="/app/profile">${t('Open my profile')}</a>` });
  if (!e.code) console.error(e);
  return empty({ title: e.code === 'offline' ? t('You are offline') : t('This did not load'), text: message(e), art: petal(e.code === 'offline' ? 'offline' : 'alert', { a: 'main', size: 64 }), action: retry && html`<button class="btn" onclick=${retry}>${icon('refresh')}${t('Try again')}</button>` });
}
/** Says "Saved", or that the change is waiting on this device. */
export const saved = (r, text = t('Saved')) => (r?.pending ? toast(t('Saved on this device. It will sync when you are online.'), { ico: 'offline' }) : toast(text));
export const demoTag = () => html`<span class="tag demo-tag">${t('Demo data')}</span>`;
