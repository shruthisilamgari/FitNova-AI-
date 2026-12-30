import { html, live } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { t, plural, bytes, day, setLanguage, LANGUAGES } from '../core/i18n.js';
import { get, send, net, queue } from '../core/api.js';
import { state, patchProfile, signOut, leave } from '../core/store.js';
import { act, card, choices, confirm, empty, field, head, load, meter, modal, notice, petal, saved, seg, showErrors, toast, toggle } from '../core/ui.js';
import { installBox } from '../core/install.js';
import { stopReminders } from '../core/reminders.js';
import { themeSwitch, refreshShell } from '../shell.js';
import { alertSettings } from './reminders.js';
import { go } from '../core/router.js';

export async function changeLanguage(code) { await patchProfile({ language: code }); await setLanguage(code); refreshShell(); go('/app/settings', { replace: true }); }

async function bye() {
  if (net.pending.length) await queue.flush();
  const n = net.pending.length;
  if (n && !await confirm({ title: t('Sign out'), text: plural(n, '{n} change has not been sent yet. Signing out deletes it.', '{n} changes have not been sent yet. Signing out deletes them.'), action: t('Sign out anyway'), danger: true })) return;
  stopReminders();
  await signOut();
  go('/', { replace: true });
}

export default function settings() {
  const me = state.me, p = me.profile;
  const line = (ico, a, title, text, control) => html`<li>${petal(ico, { a, soft: true, size: 42 })}<div class="grow"><b>${title}</b>${text ? html`<br><span class="small muted">${text}</span>` : ''}</div>${control ?? ''}</li>`;
  const link = (ico, a, title, text, href) => html`<li><a class="row nowrap grow" style="text-decoration:none;color:inherit" href=${href}>${petal(ico, { a, soft: true, size: 42 })}<span class="grow"><b>${title}</b><br><span class="small muted">${text}</span></span>${icon('right')}</a></li>`;

  function password() {
    const f = html`<form class="stack">${field({ label: t('Current password'), name: 'current_password', type: 'password', autocomplete: 'current-password', required: true })}${field({ label: t('New password'), name: 'new_password', type: 'password', autocomplete: 'new-password', required: true, minlength: 10, hint: t('At least 10 characters. A short sentence works well.') })}</form>`;
    modal({ title: t('Change password'), body: f, footer: close => [html`<button class="btn primary" onclick=${e => act(e, async () => { try { await send('POST', '/auth/change-password', Object.fromEntries(new FormData(f))); close(); toast(t('Password changed. Other devices are signed out.'), { ico: 'lock' }); } catch (err) { showErrors(f, err); } })}>${t('Change password')}</button>`] });
  }
  function remove() {
    const f = html`<div class="stack"><p>${t('This deletes your profile, plans, logs, pictures, conversations and journal from FitNova. It cannot be undone.')}</p>${notice(html`${t('You may want a copy first.')} <a class="link" href="/api/export" download>${t('Download my data')}</a>`, { ico: 'download' })}${me.is_demo ? '' : field({ label: t('Your password'), name: 'password', type: 'password', autocomplete: 'current-password' })}${field({ label: t('Type DELETE to confirm'), name: 'confirm', autocomplete: 'off' })}</div>`;
    modal({ title: t('Delete my account'), body: f, footer: close => [html`<button class="btn quiet" onclick=${close}>${t('Keep my account')}</button>`, html`<button class="btn danger" onclick=${e => act(e, async () => { if (f.querySelector('[name=confirm]').value.trim() !== 'DELETE') { f.querySelector('[name=confirm]').focus(); return; } try { await send('POST', '/auth/delete-account', { password: f.querySelector('[name=password]')?.value ?? '', confirm: 'DELETE' }); stopReminders(); close(); await leave(); go('/', { replace: true }); toast(t('Your account is deleted.')); } catch (err) { showErrors(f, err); } })}>${t('Delete for ever')}</button>`] });
  }
  const pictures = () => { const box = load(() => get('/uploads'), d => html`<div class="stack"><div class="stack" style="--g:6px"><div class="row between"><b>${t('Uploaded today')}</b><span class="num">${t('{a} of {b}', { a: bytes(d.usage.used_today), b: bytes(d.usage.daily_limit) })}</span></div>${meter(d.usage.used_today / d.usage.daily_limit, t('Uploaded today'))}<p class="small muted">${t('{n} left. It starts again at midnight, your time.', { n: bytes(d.usage.left_today) })}</p></div>
    <div class="stack" style="--g:6px"><div class="row between"><b>${t('Stored')}</b><span class="num">${t('{a} of {b}', { a: bytes(d.usage.stored), b: bytes(d.usage.storage_limit) })}</span></div>${meter(d.usage.stored / d.usage.storage_limit, t('Stored'))}</div>
    ${d.items.length ? html`<ul class="thumbs">${d.items.map(u => html`<li><img src=${u.url} alt=${u.name} loading="lazy"><span class="small">${day(u.created_at.slice(0, 10), { day: 'numeric', month: 'short' })} · ${bytes(u.bytes)}</span><button class="icon-btn s" aria-label=${t('Remove {name}', { name: u.name })} onclick=${async e => { if (await confirm({ title: t('Delete this picture?'), text: t('It also disappears from your vision board and meal log.'), action: t('Delete'), danger: true })) act(e, async () => { await send('DELETE', `/uploads/${u.id}`); box.reload(true); }); }}>${icon('trash')}</button></li>`)}</ul>` : empty({ title: t('No pictures stored'), art: petal('image', { a: 'ai', size: 56 }), text: t('Pictures are shrunk, stripped of location data and visible only to you.') })}</div>`); return box; };
  const journal = () => {
    let from = me.today, to = '', pattern = 'unsure', note = '';
    const box = load(() => get('/journal', { cache: false }), rows => html`<div class="stack" style="--g:18px"><p>${t('A private note to yourself about your cycle. It is encrypted, never used by AI and never shapes your plan.')}</p>
      <div class="row top nowrap">${field({ label: t('Started'), name: 'start', type: 'date', value: from, max: me.today, onchange: e => { from = e.target.value; } })}${field({ label: t('Ended (optional)'), name: 'end', type: 'date', value: to, onchange: e => { to = e.target.value; } })}</div>
      <div class="field"><span class="label">${t('Pattern')}</span>${choices({ options: [['regular', t('Regular')], ['irregular', t('Irregular')], ['unsure', t('Not sure')]], value: pattern, onChange: v => { pattern = v; } })}</div>${field({ label: t('Notes (optional)'), name: 'note', area: true, maxlength: 1000, value: note, oninput: e => { note = e.target.value; } })}
      <button class="btn primary" style="align-self:flex-start" onclick=${e => act(e, async () => { await send('POST', '/journal', { start: from, end: to || null, pattern, note }); note = ''; to = ''; box.reload(true); toast(t('Saved')); })}>${t('Add entry')}</button>
      ${rows.length ? html`<ul class="list">${rows.map(r => html`<li><div class="grow">${r.unreadable ? t('This entry can no longer be read.') : html`<b>${day(r.start)}${r.end ? ` – ${day(r.end)}` : ''}</b> <span class="small muted">${{ regular: t('Regular'), irregular: t('Irregular'), unsure: t('Not sure') }[r.pattern]}</span>${r.note ? html`<br>${r.note}` : ''}`}</div><button class="icon-btn s" aria-label=${t('Remove')} onclick=${e => act(e, async () => { await send('DELETE', `/journal/${r.id}`); box.reload(true); })}>${icon('trash')}</button></li>`)}</ul>` : ''}</div>`);
    modal({ title: t('My private journal'), a: 'wellness', body: box });
  };
  const alerts = live(() => alertSettings(() => alerts.update()));
  return html`<div class="stack" style="--g:18px">${head({ title: t('Settings') })}<div class="grid settings" style="--min:min(100%,420px)">
    ${card(t('Look and language'), html`<div class="stack" style="--g:18px"><div class="field"><span class="label">${t('Theme')}</span>${themeSwitch()}</div><div class="field"><span class="label">${t('Language')}</span>${choices({ options: Object.entries(LANGUAGES), value: p.language, onChange: v => act(null, () => changeLanguage(v)) })}</div><div class="field"><span class="label">${t('Units')}</span>${seg([['metric', t('Metric (cm, kg, ml)')], ['imperial', t('Imperial (ft, lb, fl oz)')]], p.units, v => act(null, async () => { await patchProfile({ units: v }); toast(t('Saved')); }), t('Units'))}</div></div>`)}
    ${card(t('Reminders'), html`<div class="stack">${alerts}<ul class="list">${link('clock', 'nutrition', t('Meal Reminders'), t('Times, snooze and gaps'), '/app/reminders')}${link('drop', 'wellness', t('Water reminders'), p.water_every_minutes ? t('On') : t('Off'), '/app/water')}</ul></div>`, { a: 'nutrition' })}
    ${card(t('Profile and plan'), html`<ul class="list">${link('user', 'main', t('My Profile'), t('Personal details, movement and food choices'), '/app/profile')}${link('star', 'challenge', t('Subscription Plans'), { basic: t('Basic Plan'), advanced: t('Advanced Plan'), premium: t('Premium Plan') }[me.tier], '/app/plans')}${link('watch', 'move', t('Connected Devices'), t('Step counts from services you connect'), '/app/devices')}</ul>`)}
    ${card(t('Privacy'), html`<div class="stack">${toggle(t('Let the AI companion use my profile and today’s plan'), p.ai_context, v => act(null, async () => { await patchProfile({ ai_context: v }); saved(null); }), t('Diet and allergies are always used, so answers stay safe.'))}<ul class="list">${line('lock', 'wellness', t('My private journal'), t('Encrypted. Only you can read it here.'), html`<button class="btn s" onclick=${journal}>${t('Open')}</button>`)}${link('shield', 'ai', t('How FitNova uses data'), t('In plain words'), '/privacy')}${line('download', 'nutrition', t('Export my data'), t('Everything FitNova stores about you, as one file.'), html`<a class="btn s" href="/api/export" download>${t('Download')}</a>`)}</ul></div>`, { a: 'ai' })}
    ${card(t('Pictures and storage'), pictures(), { a: 'ai' })}
    ${card(t('App'), html`<div class="stack">${installBox({ quiet: false })}<p class="small muted">${t('FitNova is a web app. Installed, it opens in its own window and keeps recent pages for offline use.')}</p></div>`, { a: 'move' })}
    ${card(t('Account'), html`<ul class="list">${line('mail', 'main', me.email ?? t('Demo account'), me.email ? t('Your sign-in email') : t('Deleted after one day'))}${me.is_demo ? '' : line('key', 'challenge', t('Password'), '', html`<button class="btn s" onclick=${password}>${t('Change')}</button>`)}${line('logout', 'nutrition', t('Sign out'), t('Also clears what this browser saved for offline use.'), html`<button class="btn s" onclick=${e => act(e, bye)}>${t('Sign out')}</button>`)}${line('trash', 'main', t('Delete my account'), t('Removes everything, for ever.'), html`<button class="btn s danger" onclick=${remove}>${t('Delete')}</button>`)}</ul>`)}</div></div>`;
}
