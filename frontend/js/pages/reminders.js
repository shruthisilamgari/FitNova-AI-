import { html, live } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { t, duration } from '../core/i18n.js';
import { get, save, send } from '../core/api.js';
import { state, cat, patchProfile } from '../core/store.js';
import { act, card, field, head, notice, petal, saved, toggle, toast } from '../core/ui.js';
import { ring, refreshReminders, enableNotifications, disableNotifications } from '../core/reminders.js';

const STATUS = { open: ['Coming up', 'nutrition'], done: ['Done', 'move'], skipped: ['Skipped', 'main'], snoozed: ['Snoozed', 'challenge'] };
export function alertSettings(update) {
  const p = state.me.profile, meta = state.meta;
  const set = (k, v) => patchProfile({ [k]: v }).then(() => toast(t('Saved')));
  return html`<div class="stack" style="--g:6px">${toggle(t('Notifications'), p.notify_browser && globalThis.Notification?.permission === 'granted', async (on, input) => { if (on) { input.checked = await enableNotifications(); if (input.checked) toast(t('Notifications are on.')); } else await act(null, disableNotifications); update?.(); }, t('Your browser will ask for permission.'))}
    ${toggle(t('Sound'), p.notify_sound, v => act(null, () => set('notify_sound', v)))}${toggle(t('Vibration'), p.notify_vibrate, v => act(null, () => set('notify_vibrate', v)), 'vibrate' in navigator ? '' : t('This device does not vibrate.'))}
    <p class="small muted">${meta?.push_key ? t('Reminders also arrive when FitNova is closed, on devices where you allow notifications.') : t('Reminders appear while FitNova is open in a tab or as an installed app. Reminders with the app closed need push keys on the server.')}</p>
    <button class="btn s" style="align-self:flex-start" onclick=${() => ring({ kind: 'water', title: t('This is a test reminder'), text: t('Real ones look and sound like this.') })}>${icon('bell')}${t('Try a reminder')}</button></div>`;
}
export default async function reminders({ onLeave }) {
  let d = await get('/reminders');
  const reload = async () => { d = await get('/reminders'); page.update(); };
  addEventListener('fn:reminders', reload);
  onLeave(() => removeEventListener('fn:reminders', reload));
  const change = async (slot, body) => { d = await send('PATCH', `/reminders/${slot}`, body); page.update(); refreshReminders(); toast(t('Saved')); };
  const answer = (e, slot, action, minutes = 15) => act(e, async () => {
    const r = await save('POST', `/reminders/${slot}/action`, { action, minutes }, `${cat('slots', slot)}: ${t(STATUS[action][0])}`);
    if (r.pending) { d.items.find(i => i.slot === slot).status = action; page.update(); saved(r); } else { if (r.items) d = r; page.update(); }
    refreshReminders();
  });
  const p = () => state.me.profile;
  const page = live(() => {
    const gap = Object.fromEntries(d.gaps.map(g => [g.from, g]));
    return html`<div class="stack" style="--g:18px" data-a="nutrition">${head({ title: t('Meal Reminders'), text: t('Gentle nudges at times you choose. Skip or snooze any of them.') })}<div class="split"><section class="card"><ol class="timeline">${d.items.map(i => { const [label, a] = STATUS[i.status], g = gap[i.slot]; return html`<li class=${i.enabled ? '' : 'off'}><div class="time-row">${petal('bowl', { a: i.enabled ? a : 'nutrition', soft: i.status === 'open', size: 46 })}<div class="grow"><b>${cat('slots', i.slot)}</b> ${i.enabled ? html`<span class="tag" data-a=${a}>${t(label)}</span>` : html`<span class="small muted">${t('Off')}</span>`}
        <div class="row tight" style="margin-top:6px"><input type="time" style="width:auto" value=${i.at} aria-label=${t('Time for {meal}', { meal: cat('slots', i.slot) })} onchange=${e => { if (e.target.value) act(null, () => change(i.slot, { at: e.target.value })); }}>
        ${i.enabled && i.status !== 'done' ? [html`<button class="btn s fill" data-f=${`d-${i.slot}`} onclick=${e => answer(e, i.slot, 'done')}>${t('Done')}</button>`, html`<button class="btn s" data-f=${`s-${i.slot}`} onclick=${e => answer(e, i.slot, 'snoozed')}>${t('Snooze 15 min')}</button>`, i.status !== 'skipped' ? html`<button class="btn s quiet" data-f=${`k-${i.slot}`} onclick=${e => answer(e, i.slot, 'skipped')}>${t('Skip')}</button>` : ''] : i.enabled ? html`<button class="btn s quiet" onclick=${e => answer(e, i.slot, 'open')}>${t('Undo')}</button>` : ''}</div>${i.snooze_until && i.status === 'snoozed' ? html`<p class="small muted">${t('Again at {time}', { time: new Intl.DateTimeFormat([], { hour: 'numeric', minute: '2-digit', timeZone: p().timezone }).format(new Date(i.snooze_until)) })}</p>` : ''}</div>
        <label class="switch"><span class="sr">${t('Remind me for {meal}', { meal: cat('slots', i.slot) })}</span><input type="checkbox" role="switch" checked=${i.enabled} onchange=${e => act(null, () => change(i.slot, { enabled: e.target.checked }))}></label></div>
        ${g ? html`<p class=${`gap ${g.status}`}>${duration(g.minutes)}<span class="small"> ${g.status === 'wide' ? t('longer than your usual range') : g.status === 'close' ? t('shorter than your usual range') : t('within your range')}</span></p>` : ''}</li>`; })}</ol>${d.ordered ? '' : notice(t('Some meal times are out of order. Check them if that was not on purpose.'), { a: 'challenge' })}</section>
      <aside class="stack">${card(t('Gaps between meals'), html`<div class="stack"><p class="small muted">${t('Tell us the gap that suits you. This only labels the times above. It is not medical advice.')}</p><div class="row nowrap">${field({ label: t('Shortest'), name: 'gmin', options: [60, 90, 120, 150, 180].map(m => [m, duration(m)]), value: p().meal_gap_min, onchange: e => act(null, async () => { await patchProfile({ meal_gap_min: +e.target.value }); await reload(); }) })}${field({ label: t('Longest'), name: 'gmax', options: [180, 240, 300, 360, 420].map(m => [m, duration(m)]), value: p().meal_gap_max, onchange: e => act(null, async () => { await patchProfile({ meal_gap_max: +e.target.value }); await reload(); }) })}</div></div>`)}${card(t('How to remind me'), alertSettings(() => page.update()))}</aside></div></div>`;
  });
  return page;
}
