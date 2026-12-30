import { html, live } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { t, when, plural } from '../core/i18n.js';
import { get, send } from '../core/api.js';
import { act, confirm, head, notice, petal, toast } from '../core/ui.js';
const LOOK = { 'google-health': ['watch', 'move'], 'apple-health': ['heart', 'wellness'], 'health-connect': ['bolt', 'nutrition'] };
const STATE = { not_configured: ['Not set up on this server', 'challenge'], needs_app: ['Needs a phone app', 'main'], available: ['Ready to connect', 'nutrition'], connected: ['Connected', 'move'], error: ['Needs attention', 'main'], disconnected: ['Ready to connect', 'nutrition'] };
export default async function devices({ query }) {
  let list = await get('/devices');
  const reload = async () => { list = await get('/devices'); page.update(); };
  const result = query.get('result');
  const page = live(() => html`<div class="stack" style="--g:18px">${head({ title: t('Connected Devices'), text: t('Only real readings from a service you connect ever appear in FitNova. Until then, you can type your steps in.') })}
    ${result ? notice(result === 'connected' ? t('Connected. Your steps will sync now.') : t('The connection was not completed. Nothing was shared.'), { ico: result === 'connected' ? 'check' : 'alert', a: result === 'connected' ? 'move' : 'main' }) : ''}
    <div class="stack">${list.map(d => { const [ic, a] = LOOK[d.id] ?? ['watch', 'move'], [label, tone] = STATE[d.status] ?? STATE.available; return html`<section class="card row top nowrap device">${petal(ic, { a, size: 58 })}<div class="grow stack" style="--g:8px"><div class="row"><h2>${t(d.name)}</h2><span class="tag" data-a=${tone}>${t(label)}</span></div><p>${t(d.note)}</p>${d.detail ? html`<p class="small muted">${t(d.detail)}</p>` : ''}${d.last_synced_at ? html`<p class="small muted">${t('Last synced {time}', { time: when(d.last_synced_at) })}</p>` : ''}
      ${d.kind === 'web' && !['not_configured'].includes(d.status) ? html`<div class="row">${d.status === 'connected' ? [html`<button class="btn s fill" onclick=${e => act(e, async () => { const r = await send('POST', `/devices/${d.id}/sync`); toast(plural(r.days ?? 0, '{n} day of steps updated', '{n} days of steps updated')); await reload(); })}>${icon('refresh')}${t('Sync now')}</button>`, html`<button class="btn s quiet danger" onclick=${async e => { if (await confirm({ title: t('Disconnect?'), text: t('FitNova forgets its access. Steps already saved stay in your history.'), action: t('Disconnect'), danger: true })) act(e, async () => { await send('DELETE', `/devices/${d.id}`); await reload(); }); }}>${t('Disconnect')}</button>`] : html`<button class="btn s fill" onclick=${e => act(e, async () => { const r = await send('POST', `/devices/${d.id}/connect`); location.assign(r.url); })}>${t('Connect')}</button>`}</div>` : ''}</div></section>`; })}</div>
    <p><a class="link" data-a="move" href="/app/activity">${t('Add steps by hand')}</a></p></div>`);
  return page;
}
