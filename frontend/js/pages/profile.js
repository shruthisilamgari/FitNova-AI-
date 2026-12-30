import { html, live } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { t, day, num, listOf, language } from '../core/i18n.js';
import { send } from '../core/api.js';
import { state, cat, patchProfile, loadMe } from '../core/store.js';
import { act, card, demoTag, field, head, modal, notice, petal, showErrors, toast } from '../core/ui.js';
import { pieces } from '../core/prefs.js';
import { tellGuardian } from './auth.js';

const GROUP = { kids: ['Kids', 'smile', 'challenge'], teens: ['Teens', 'bolt', 'nutrition'], adults: ['Adults', 'dumbbell', 'main'], seniors: ['Seniors', 'heart', 'wellness'] };
const imperial = () => state.me.profile.units === 'imperial';
export const height = cm => { if (!imperial()) return `${num(cm, 1)} cm`; const inches = Math.round(cm / 2.54); return `${Math.floor(inches / 12)} ft ${inches % 12} in`; };
export const weight = kg => (imperial() ? `${num(kg * 2.20462, 1)} lb` : `${num(kg, 1)} kg`);

export default function profile() {
  function edit(title, names, keys, a = 'main', replan = false) {
    const v = { ...state.me.profile }, p = pieces(v, (k, x) => { v[k] = x; }), body = html`<div class="stack" style="--g:24px">${names.map(n => p[n]())}</div>`;
    modal({ title, wide: true, a, body, footer: close => [html`<button class="btn quiet" onclick=${close}>${t('Cancel')}</button>`, html`<button class="btn primary" onclick=${e => act(e, async () => {
      if (keys.includes('environments') && (!v.environments.length || !v.days.length)) { toast(t('Please choose at least one place and one day.'), { ico: 'alert' }); return; }
      try { await patchProfile(Object.fromEntries(keys.filter(k => k !== 'weight_kg' || !state.me.is_minor).map(k => [k, v[k]])), { replan }); close(); page.update(); toast(t('Saved')); } catch (err) { showErrors(body, err); }
    })}>${replan ? t('Save and rebuild') : t('Save')}</button>`] });
  }
  function guardian() {
    const f = html`<div class="stack"><p>${t('We will send a link to someone who looks after you. AI features and uploads open once they approve.')}</p>${field({ label: t('Their name'), name: 'name', maxlength: 120, value: state.me.guardian?.name ?? '' })}${field({ label: t('Their email'), name: 'email', type: 'email', value: state.me.guardian?.email ?? '' })}</div>`;
    modal({ title: t('Parent or guardian'), a: 'wellness', body: f, footer: close => [html`<button class="btn primary" onclick=${e => act(e, async () => { try { const r = await send('POST', '/auth/guardian', { name: f.querySelector('[name=name]').value.trim(), email: f.querySelector('[name=email]').value.trim() }); close(); await loadMe(); page.update(); await tellGuardian(r); } catch (err) { showErrors(f, err); } })}>${t('Send the link')}</button>`] });
  }
  const names = (list, group) => (list?.length ? listOf(list.map(k => cat(group, k))) : t('None'));
  const rows = list => html`<dl class="facts-list">${list.filter(Boolean).map(([k, v]) => html`<div><dt>${k}</dt><dd>${v}</dd></div>`)}</dl>`;
  const page = live(() => {
    const me = state.me, p = me.profile, [label, ico, a] = GROUP[me.age_group] ?? GROUP.adults;
    const change = (title, ...args) => html`<button class="btn s" onclick=${() => edit(title, ...args)}>${icon('edit')}${t('Edit')}</button>`;
    return html`<div class="stack" style="--g:18px"><section class="card who" data-a=${a}><span class="petal who-face" aria-hidden="true">${p.full_name.trim()[0]?.toUpperCase()}</span><div class="grow">${head({ title: p.full_name, text: '' })}<div class="chips" style="margin-top:8px"><span class="tag">${icon(ico)}${t(label)}</span><span class="tag" data-a="challenge">${icon('star')}${{ basic: t('Basic Plan'), advanced: t('Advanced Plan'), premium: t('Premium Plan') }[me.tier]}</span>${me.is_demo ? demoTag() : ''}</div></div><a class="btn" href="/app/settings">${icon('gear')}${t('Settings')}</a></section>
      ${me.is_minor ? html`<section class="card row top nowrap" data-a="wellness">${petal('shield', { a: 'wellness', size: 52 })}<div class="grow stack" style="--g:8px"><h2>${t('Parent or guardian')}</h2><p>${{ granted: t('{name} approved your account.', { name: me.guardian?.name }), pending: t('Waiting for {name} to approve.', { name: me.guardian?.name }), declined: t('{name} did not approve AI features and uploads.', { name: me.guardian?.name }) }[me.guardian?.status] ?? t('No parent or guardian has been asked yet.')}</p><p class="small muted">${t('For your age, FitNova leaves out weight, calorie targets and body measurements.')}</p>${me.guardian?.status === 'granted' ? '' : html`<button class="btn s" style="align-self:flex-start" onclick=${guardian}>${t('Send the link again')}</button>`}</div></section>` : ''}
      <div class="grid" style="--min:min(100%,380px)">
      ${card(t('About me'), rows([me.email && [t('Email'), me.email], [t('Date of birth'), `${day(me.date_of_birth, { day: 'numeric', month: 'long', year: 'numeric' })} (${num(me.age)})`], p.gender && [t('Gender'), p.gender], p.height_cm && [t('Height'), height(p.height_cm)], !me.is_minor && p.weight_kg && [t('Weight'), weight(p.weight_kg)], [t('Language'), new Intl.DisplayNames([language()], { type: 'language' }).of(p.language)]]), { actions: change(t('About me'), ['about'], ['full_name', 'gender', 'height_cm', 'weight_kg', 'units']) })}
      ${card(t('Movement'), rows([[t('Places'), names(p.environments, 'places')], p.environments.includes('home') && [t('At home'), names(p.home_styles, 'home_styles')], [t('Goals'), p.goals.length ? listOf(p.goals.map(g => t(me.goals[g] ?? g))) : t('None')], [t('Experience'), cat('levels', p.level)], [t('Days'), listOf(p.days.map(n => day(`2026-01-0${5 + n}`, { weekday: 'short' })))], [t('Session length'), t('{m} min', { m: num(p.minutes) })], [t('Equipment'), names(p.equipment, 'equipment')], [t('Programme'), t('{n} months', { n: num(p.programme_months) })]]), { a: 'move', actions: change(t('Movement'), ['places', 'homeStyles', 'goals', 'level', 'days', 'minutes', 'intensity', 'equipment', 'activities', 'programme'], ['environments', 'home_styles', 'goals', 'level', 'days', 'minutes', 'intensity', 'equipment', 'activities', 'programme_months'], 'move', true) })}
      ${card(t('Food'), rows([[t('Diet'), cat('diets', p.diet)], [t('Allergies'), names(p.allergies, 'allergens')], [t('Intolerances'), names(p.intolerances, 'intolerances')], [t('Dislikes'), p.dislikes.length ? listOf(p.dislikes) : t('None')], [t('Cuisines'), names(p.cuisines, 'cuisines')], [t('Budget'), cat('budgets', p.budget)], [t('Longest cooking time'), t('{m} min', { m: num(p.max_cook_minutes) })]]), { a: 'nutrition', actions: change(t('Food'), ['diet', 'allergies', 'intolerances', 'dislikes', 'cuisines', 'budget', 'cookTime', 'pantry'], ['diet', 'allergies', 'intolerances', 'dislikes', 'cuisines', 'budget', 'pantry', 'max_cook_minutes'], 'nutrition') })}</div>
      ${notice(t('Your date of birth decides which features are suitable, so it cannot be changed here.'), { ico: 'info' })}</div>`;
  });
  return page;
}
