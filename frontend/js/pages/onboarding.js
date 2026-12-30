import { html, live } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { bloom, PETALS } from '../core/bloom.js';
import { t, num, LANGUAGES, language, setLanguage, isoDay } from '../core/i18n.js';
import { send } from '../core/api.js';
import { state, cat, loadMe, patchProfile } from '../core/store.js';
import { act, petal, field, notice, meter, showErrors, choices } from '../core/ui.js';
import { pieces } from '../core/prefs.js';
import { go, render } from '../core/router.js';
import { startReminders } from '../core/reminders.js';

const KEYS = ['full_name', 'gender', 'height_cm', 'weight_kg', 'units', 'environments', 'home_styles', 'goals', 'level', 'days', 'minutes', 'equipment', 'activities', 'intensity', 'programme_months', 'diet', 'allergies', 'intolerances', 'dislikes', 'cuisines', 'budget', 'pantry', 'max_cook_minutes', 'track_steps'];
const AGE_TEXT = { kids: ['ball', 'Short, playful sessions with clear pictures. No calories, no weight, no rankings.'], teens: ['bolt', 'Build skills and energy for sport, school and friends. No body targets.'], adults: ['dumbbell', 'Plans that fit work, family and the time you really have.'], seniors: ['heart', 'Steady strength, balance and ease, with a gentler version of every movement.'] };

export default function onboarding() {
  const me = state.me;
  let draft;
  try { draft = JSON.parse(sessionStorage.getItem('fn-setup')); } catch { draft = null; }
  const v = { ...Object.fromEntries(KEYS.map(k => [k, me.profile[k]])), ...(draft?.v ?? {}) };
  let at = draft?.at ?? 0, cycle = draft?.cycle ?? { wants: false, start: '', end: '', pattern: 'unsure', note: '' };
  if (!v.environments?.length) v.environments = ['home'];
  const keep = () => { try { sessionStorage.setItem('fn-setup', JSON.stringify({ v, at, cycle: { ...cycle, note: '' } })); } catch { /* private mode */ } };
  const set = (k, x) => { v[k] = x; keep(); if (k === 'environments') homeBox.update(); };
  const p = pieces(v, set);
  const homeBox = live(() => (v.environments.includes('home') ? p.homeStyles() : ''));
  const [ageIcon, ageText] = AGE_TEXT[me.age_group];
  const cycleBox = live(() => html`<div class="stack">${choices({ options: [[false, t('Skip this')], [true, t('Keep a private journal')]], value: cycle.wants, onChange: x => { cycle.wants = x; keep(); cycleBox.update(); } })}
    ${cycle.wants ? html`<div class="grid" style="--min:200px">${field({ label: t('First day of your last period'), name: 'start', type: 'date', max: isoDay(new Date()), value: cycle.start, onchange: e => { cycle.start = e.target.value; keep(); } })}${field({ label: t('Last day (optional)'), name: 'end', type: 'date', max: isoDay(new Date()), value: cycle.end, onchange: e => { cycle.end = e.target.value; keep(); } })}
      ${field({ label: t('Is your cycle regular?'), name: 'pattern', options: [['unsure', t('Not sure')], ['regular', t('Mostly regular')], ['irregular', t('Often irregular')]], value: cycle.pattern, onchange: e => { cycle.pattern = e.target.value; keep(); } })}</div>${field({ label: t('Notes for yourself (optional)'), name: 'note', area: true, maxlength: 1000, value: cycle.note, oninput: e => { cycle.note = e.target.value; } })}` : ''}</div>`);
  const steps = [
    { title: t('Welcome, {name}', { name: v.full_name.split(' ')[0] }), a: 'main', body: () => html`<div class="stack"><div class="card tint row nowrap" data-a="challenge">${petal(ageIcon, { a: 'challenge', size: 58 })}<div><h3>${cat('age_groups', me.age_group)} · ${num(me.age)}</h3><p>${t(ageText)}</p></div></div>
      <div class="field"><span class="label">${t('Which language would you like?')}</span>${choices({ options: Object.entries(LANGUAGES), value: language(), onChange: async l => { await setLanguage(l); await patchProfile({ language: l }).catch(() => {}); render(); } })}</div></div>` },
    { title: t('About you'), a: 'challenge', body: p.about },
    { title: t('Your space'), a: 'move', body: () => html`<div class="stack" style="--g:24px">${p.places()}${homeBox}</div>`, ok: () => v.environments.length || t('Please choose at least one place.') },
    { title: t('Your goals'), a: 'main', body: p.goals },
    { title: t('How you like to move'), a: 'move', body: () => html`<div class="stack" style="--g:24px">${p.level()}${p.days()}<div class="row top" style="--g:32px">${p.minutes()}${p.intensity()}</div>${p.equipment()}${p.activities()}</div>`, ok: () => v.days.length || t('Please choose at least one day.') },
    { title: t('Food you enjoy'), a: 'nutrition', body: () => html`<div class="stack" style="--g:24px">${p.diet()}${p.allergies()}${p.intolerances()}${p.dislikes()}${p.cuisines()}<div class="row top" style="--g:32px">${p.budget()}${p.cookTime()}</div>${p.pantry()}</div>` },
    { title: t('A private journal, only if you want it'), a: 'wellness', body: () => html`<div class="stack"><p>${t('Some people like to note their menstrual cycle. This is completely optional, encrypted, and visible only to you. FitNova makes no predictions or medical claims from it.')}</p>${cycleBox}</div>` },
    { title: t('Your programme'), a: 'ai', body: () => html`<div class="stack" style="--g:24px">${p.programme()}${p.steps()}${notice(t('You can change every answer later in your profile.'), { ico: 'edit' })}</div>` },
  ];
  const box = live(() => {
    const s = steps[at], filled = Object.fromEntries(PETALS.map(([k], n) => [k, Math.min(1, Math.max(0, (at + 1) / steps.length * 6 - n))]));
    return html`<div class="setup" data-a=${s.a}><header class="setup-top"><div class="setup-bloom" aria-hidden="true">${bloom({ values: filled })}</div><div class="grow"><p class="on-page small">${t('Step {n} of {total}', { n: num(at + 1), total: num(steps.length) })}</p>${meter((at + 1) / steps.length, t('Step {n} of {total}', { n: num(at + 1), total: num(steps.length) }))}</div></header>
      <h1 tabindex="-1">${s.title}</h1><div class="setup-body">${s.body()}</div>
      <footer class="setup-foot">${at ? html`<button class="btn quiet" onclick=${() => move(-1)}>${icon('left')}${t('Back')}</button>` : html`<button class="btn quiet" onclick=${async () => { const { signOut } = await import('../core/store.js'); await signOut(); go('/'); }}>${t('Sign out')}</button>`}<button class="btn primary end" onclick=${e => next(e)}>${at === steps.length - 1 ? t('Build my plan') : t('Continue')}</button></footer></div>`;
  });
  function move(by) { at += by; keep(); box.update(); scrollTo(0, 0); box.querySelector('h1').focus({ preventScroll: true }); }
  async function next(e) {
    const ok = steps[at].ok?.() ?? true;
    if (ok !== true && typeof ok === 'string') { const { toast } = await import('../core/ui.js'); toast(ok, { ico: 'alert' }); return; }
    if (at < steps.length - 1) { move(1); return; }
    await act(e, async () => {
      try {
        if (cycle.wants && cycle.start) { await send('POST', '/journal', { start: cycle.start, end: cycle.end || null, pattern: cycle.pattern, note: cycle.note }); cycle.wants = false; }
        const answers = { ...v };
        if (me.is_minor) delete answers.weight_kg;
        await send('POST', '/onboarding', answers);
      } catch (err) {
        if (err.fields?.full_name || err.fields?.height_cm || err.fields?.weight_kg) { at = 1; box.update(); showErrors(box, err); return; }
        throw err;
      }
      try { sessionStorage.removeItem('fn-setup'); } catch { /* private mode */ }
      await loadMe();
      startReminders();
      go('/app', { replace: true });
    });
  }
  return box;
}
