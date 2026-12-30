import { html, live, mount } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { t, num, when } from '../core/i18n.js';
import { get, send } from '../core/api.js';
import { state, patchProfile } from '../core/store.js';
import { act, confirm, head, notice, oops, toggle, toast, modal } from '../core/ui.js';
import { chatView } from '../core/chat.js';
import { setQuery } from '../core/router.js';

export default async function companion({ query }) {
  let list = await get('/ai/conversations'), at = query.get('c');
  if (at && !list.some(c => c.id === at)) at = null;
  const refresh = async () => { try { list = await get('/ai/conversations'); side.update(); } catch (e) { oops(e); } };
  const chat = chatView({ conversation: at, onStart: id => { at = id; setQuery({ c: id }); refresh(); } });
  const open = id => { at = id; setQuery({ c: id ?? '' }); chat.open(id); side.update(); dialog?.close(); };
  let dialog = null;
  const remove = async (e, c) => { if (await confirm({ title: t('Delete this conversation?'), text: c.title, action: t('Delete'), danger: true })) act(e, async () => { await send('DELETE', `/ai/conversations/${c.id}`); if (at === c.id) open(null); await refresh(); }); };
  const side = live(() => html`<div class="stack" style="--g:12px"><button class="btn fill" onclick=${() => open(null)}>${icon('plus')}${t('New conversation')}</button>${list.length ? html`<ul class="convos">${list.map(c => html`<li class=${c.id === at ? 'on' : ''}><button class="grow" aria-current=${c.id === at ? 'true' : null} onclick=${() => open(c.id)}><b>${c.title}</b><span class="small muted">${when(c.updated_at)}</span></button><button class="icon-btn s" aria-label=${t('Remove {name}', { name: c.title })} onclick=${e => remove(e, c)}>${icon('trash')}</button></li>`)}</ul>` : html`<p class="small muted">${t('Your conversations will be listed here.')}</p>`}</div>`);
  const about = () => modal({ title: t('What the companion knows'), a: 'ai', body: html`<div class="stack">${toggle(t('Use my profile and today’s plan'), state.me.profile.ai_context, on => act(null, async () => { await patchProfile({ ai_context: on }); toast(t('Saved')); }), t('Goals, equipment, schedule and recent activity. Never your name, email, weight or private journal. Diet and allergies are always used, so answers stay safe.'))}
    ${notice(state.meta.ai.text ? t('Answers come from {provider}. Your question and the details above are sent to it.', { provider: state.meta.ai.text }) : t('No AI model is connected. Answers come from the FitNova library on this server.'), { ico: 'info' })}<p class="small">${t('It looks up FitNova’s own recipes, exercises and help pages first, by matching words, and links to what it used.')}</p><p class="small muted">${t('{a} of {b} questions used today', { a: num(state.me.used.chat), b: num(state.me.limits.chat) })}</p></div>` });
  const page = html`<div class="stack" style="--g:14px" data-a="ai">${head({ title: t('AI Fitness Companion'), actions: [html`<button class="btn s only-narrow" onclick=${() => { dialog = modal({ title: t('Conversations'), a: 'ai', body: side }); }}>${icon('clock')}${t('Conversations')}</button>`, html`<button class="btn s" onclick=${about}>${icon('lock')}${t('What it knows')}</button>`] })}<div class="companion"><aside class="card only-wide convo-side"></aside><section class="card chat-card">${chat}</section></div></div>`;
  if (innerWidth >= 1000) mount(page.querySelector('.convo-side'), side);
  return page;
}
