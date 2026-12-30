import { html, live } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { t, num, bytes } from '../core/i18n.js';
import { get, send } from '../core/api.js';
import { state, loadMe } from '../core/store.js';
import { act, confirm, head, notice, petal, toast } from '../core/ui.js';

const PLAN = { basic: ['Basic', 'Explore', 'leaf', 'move', 'Everything you need to begin.'], advanced: ['Advanced', 'Personalise', 'bolt', 'nutrition', 'AI that knows your plate and your week.'], premium: ['Premium', 'Elevate', 'star', 'ai', 'Form checks, video study and your year ahead.'] };
const POINTS = {
  basic: ['Personal profile and activity planner', 'Exercise library', 'Recipe library and meal logging', '30 days of activity history', 'A few AI companion questions a day'],
  advanced: ['Everything in Basic', 'AI meal photos and nutrition insights', 'AI workout explanations', 'Weekly reports that adapt your schedule', 'More AI recipes and companion questions', 'Six months of history'],
  premium: ['Everything in Advanced', 'The most AI companion questions', 'AI that watches workout videos', 'AI Workout Form Detective', 'All challenges and the one-year vision board', 'Full history and downloadable reports', 'More room for pictures'],
};
export default async function plans({ query }) {
  let s = await get('/subscription');
  const tiers = state.meta.tiers, back = query.get('checkout');
  if (back === 'done') { await loadMe().catch(() => {}); s = await get('/subscription'); }
  const yes = v => (v === true ? html`<span class="yes">${icon('check')}<span class="sr">${t('Included')}</span></span>` : v === false || v === 0 ? html`<span class="muted" aria-hidden="true">–</span><span class="sr">${t('Not included')}</span>` : v);
  const perDay = k => tier => (tiers[tier][k] ? t('{n} a day', { n: num(tiers[tier][k]) }) : 0);
  const ROWS = [[t('AI companion questions'), perDay('chat')], [t('AI recipes'), perDay('recipe')], [t('Meal photo scans'), perDay('photo')], [t('Video guides'), perDay('video')], [t('AI watches the video itself'), k => tiers[k].video_watch], [t('Weekly review and suggestions'), k => tiers[k].weekly_review], [t('Form Detective'), k => tiers[k].form], [t('Vision board'), k => tiers[k].vision], [t('Premium challenges'), k => tiers[k].premium_challenges], [t('Downloadable reports'), k => tiers[k].reports],
    [t('History in charts'), k => (tiers[k].history_days > 1000 ? t('All of it') : t('{n} days', { n: num(tiers[k].history_days) }))], [t('Daily upload allowance'), () => bytes(s.usage.daily_limit)], [t('Storage for pictures'), k => bytes(tiers[k].storage_bytes)], [t('Largest picture'), k => bytes(tiers[k].file_bytes)]];
  const choose = (e, tier) => act(e, async () => {
    if (tier === 'basic' && s.tier !== 'basic' && !(await confirm({ title: t('Move to Basic?'), text: t('Your records stay. Features of your current plan close, and open again if you come back.'), action: t('Move to Basic') }))) return;
    const r = await send('POST', '/subscription', { tier });
    if (r.checkout_url) { location.assign(r.checkout_url); return; }
    await loadMe(); s = await get('/subscription'); page.update();
    toast(r.mode === 'test' ? t('Switched for testing. No payment was taken.') : t('Your plan is changed.'));
  });
  const page = live(() => html`<div class="stack" style="--g:22px">${head({ title: t('Subscription Plans'), text: t('Change any time. Your records are yours on every plan.') })}
    ${back === 'done' ? notice(s.tier === 'basic' ? t('Thank you. The plan opens as soon as the payment provider confirms it, usually within a minute.') : t('Thank you. Your plan is active.'), { ico: 'check', a: 'move' }) : back === 'cancelled' ? notice(t('Checkout was cancelled. You have not been charged.'), { ico: 'info', a: 'main' }) : ''}
    ${s.payments === 'test' ? notice(html`<b>${t('Test mode.')}</b> ${t('No payment provider is connected, so plans can be switched freely to try their features. No money is taken and no prices are set.')}`, { ico: 'info', a: 'challenge' }) : s.payments === 'stripe_test' ? notice(t('Stripe is connected in its test mode. Only Stripe’s test cards work, and no money is taken.'), { ico: 'info', a: 'challenge' }) : ''}
    <div class="plans">${Object.entries(PLAN).map(([k, [name, word, ico, a, line]]) => { const mine = s.tier === k; return html`<article class=${`plan ${mine ? 'mine' : ''}`} data-a=${a}><div class="plan-top">${petal(ico, { a, size: 62 })}<div><h2>${t(name)}</h2><p>${t(word)}</p></div></div><p class="lead">${t(line)}</p><ul>${POINTS[k].map(p => html`<li>${icon('check')}<span>${t(p)}</span></li>`)}</ul>${mine ? html`<span class="btn wide current">${icon('check')}${t('Your plan')}${s.mode === 'test' ? ` · ${t('test')}` : ''}</span>` : html`<button class=${`btn wide ${k === 'basic' ? '' : 'fill'}`} data-f=${k} onclick=${e => choose(e, k)}>${s.payments === 'test' ? t('Try {plan}', { plan: t(name) }) : t('Choose {plan}', { plan: t(name) })}</button>`}</article>`; })}</div>
    <section class="card"><header><h2>${t('Side by side')}</h2></header><div class="tablewrap"><table class="compare"><thead><tr><th scope="col"><span class="sr">${t('Feature')}</span></th>${Object.keys(PLAN).map(k => html`<th scope="col" data-a=${PLAN[k][3]} class=${s.tier === k ? 'mine' : ''}>${t(PLAN[k][0])}</th>`)}</tr></thead><tbody>${ROWS.map(([label, f]) => html`<tr><th scope="row">${label}</th>${Object.keys(PLAN).map(k => html`<td data-a=${PLAN[k][3]} class=${s.tier === k ? 'mine' : ''}>${yes(f(k))}</td>`)}</tr>`)}</tbody></table></div></section></div>`);
  return page;
}
