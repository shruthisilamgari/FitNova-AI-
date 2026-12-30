import { html, live, mount } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { bloom } from '../core/bloom.js';
import { t, language, isoDay } from '../core/i18n.js';
import { send, get } from '../core/api.js';
import { field, showErrors, values, act, check, petal, notice, modal } from '../core/ui.js';
import { publicTop, tryDemo } from './landing.js';
import { state } from '../core/store.js';
import { themeChoice } from '../core/theme.js';

const frame = (title, text, body, a = 'main') => html`<div class="public">${publicTop()}<main class="auth"><div class="auth-art" aria-hidden="true">${bloom({ animate: true, spin: true })}</div><section class="card auth-card" data-a=${a}><h1 tabindex="-1">${title}</h1>${text ? html`<p class="muted">${text}</p>` : ''}${body}</section></main></div>`;
function form(fields, button, submit) {
  const f = html`<form class="stack" novalidate onsubmit=${e => { e.preventDefault(); act(f.querySelector('[type=submit]'), async () => { try { const blank = [...f.querySelectorAll('input[required]')].filter(x => !x.value.trim()); if (blank.length) throw { fields: Object.fromEntries(blank.map(x => [x.name, 'Please fill this in.'])) }; await submit(values(f), f); } catch (err) { showErrors(f, err); } }); }}>${fields}<button class="btn primary wide" type="submit">${button}</button></form>`;
  return f;
}
const enter = async next => (await import('../main.js')).signedIn({ next });
const safeNext = q => { const n = q.get('next') ?? ''; return /^\/app(\/|$|\?)/.test(n) ? n : ''; };

export function login({ query }) {
  return frame(t('Welcome back'), t('Good to see you again.'), [form([
    field({ label: t('Email'), name: 'email', type: 'email', autocomplete: 'email', required: true }), field({ label: t('Password'), name: 'password', type: 'password', autocomplete: 'current-password', required: true })],
  t('Sign in'), async v => { await send('POST', '/auth/login', v); await enter(safeNext(query)); }),
  html`<div class="row between"><a href="/forgot">${t('Forgot your password?')}</a><a href="/register">${t('Create an account')}</a></div>`, html`<button class="btn quiet wide" onclick=${tryDemo}>${t('Explore the demo')}</button>`]);
}

/** Step one: the four age cards. Step two: details, with a guardian for anyone under 18. */
const GROUPS = [['kids', '10–12', 'ball', 'move', 'Kids', 'Playful movement and learning'], ['teens', '13–19', 'bolt', 'ai', 'Teens', 'Skills, sport and healthy routines'], ['adults', '20–59', 'dumbbell', 'main', 'Adults', 'Plans that fit a busy week'], ['seniors', '60+', 'heart', 'challenge', 'Seniors', 'Steady strength, balance and ease']];
function ageOn(dob) {
  const d = new Date(dob), n = new Date();
  return n.getFullYear() - d.getFullYear() - (n < new Date(n.getFullYear(), d.getMonth(), d.getDate()) ? 1 : 0);
}
export function register() {
  let group = null;
  const box = live(() => (group ? details() : html`<p class="muted">${t('Which age group are you in?')}</p><div class="pick age-pick">${GROUPS.map(([k, range, ico, a, name, text]) => html`<button type="button" data-a=${a} data-f=${k} onclick=${() => { group = k; box.update(); box.querySelector('input')?.focus(); }}>${petal(ico, { a, size: 54 })}<span><b>${t(name)} <span class="num">${range}</span></b><br><span class="small muted">${t(text)}</span></span></button>`)}</div>`));
  function details() {
    const [, range, ico, a, name] = GROUPS.find(g => g[0] === group), guardian = html`<div></div>`;
    const showGuardian = () => {
      const dob = f.elements.date_of_birth.value, young = dob ? ageOn(dob) < 18 : group === 'kids';
      if (!!guardian.firstElementChild === young) return;
      mount(guardian, young ? html`<fieldset class="stack">${notice(t('Because you are under 18, a parent or guardian needs to approve AI features and uploads. We send them a link.'), { ico: 'shield', a: 'wellness' })}${field({ label: t('Parent or guardian name'), name: 'guardian_name', autocomplete: 'off', required: true })}${field({ label: t('Parent or guardian email'), name: 'guardian_email', type: 'email', autocomplete: 'off', required: true })}</fieldset>` : '');
    };
    const f = form([
      html`<div class="row nowrap">${petal(ico, { a, size: 46 })}<span class="grow"><b>${t(name)}</b> <span class="num">${range}</span></span><button type="button" class="link" onclick=${() => { group = null; box.update(); }}>${t('Change')}</button></div>`,
      field({ label: t('Your name'), name: 'full_name', autocomplete: 'name', required: true, maxlength: 120 }),
      field({ label: t('Date of birth'), name: 'date_of_birth', type: 'date', required: true, min: '1905-01-01', max: isoDay(new Date()), hint: t('We use your real age to choose safe movements.'), onchange: () => showGuardian() }),
      guardian,
      field({ label: t('Email'), name: 'email', type: 'email', autocomplete: 'email', required: true }), field({ label: t('Password'), name: 'password', type: 'password', autocomplete: 'new-password', required: true, hint: t('At least 10 characters. A short sentence works well.') }),
      check(html`${t('I agree to how FitNova uses my data.')} <a href="/privacy" target="_blank">${t('Read the privacy notes')}</a>`, { name: 'accept_privacy' })],
    t('Create my account'), async v => {
      const { guardian_name, guardian_email, ...rest } = v;
      const r = await send('POST', '/auth/register', { ...rest, accept_privacy: !!v.accept_privacy, age_category: group, language: language(), timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Kolkata', guardian: guardian_email ? { name: guardian_name, email: guardian_email } : null });
      if (themeChoice() !== 'system') await send('PATCH', '/profile', { theme: themeChoice() }).catch(() => {});
      if (r.guardian_request) await tellGuardian(r.guardian_request);
      await enter();
    });
    setTimeout(showGuardian);
    return f;
  }
  return frame(t('Create your account'), '', [box, html`<p class="center">${t('Already a member?')} <a href="/login">${t('Sign in')}</a></p>`]);
}
export const tellGuardian = r => new Promise(ok => {
  modal({ title: t('Ask your parent or guardian'), a: 'wellness', onClose: ok, body: r.sent ? html`<p>${t('We sent them an email with a link. You can start using FitNova now, and AI features open once they approve.')}</p>`
    : html`<div class="stack"><p>${t('Email is not set up on this server, so no message was sent.')}</p>${r.demo_link ? html`<p>${t('This is a development server, so here is the approval link for testing:')}</p><a class="btn" href=${r.demo_link} target="_blank" rel="noopener">${icon('external')}${t('Open the approval page')}</a>` : ''}</div>`,
  footer: close => [html`<button class="btn primary" onclick=${close}>${t('Continue')}</button>`] });
});

export function forgot() {
  const off = state.meta && !state.meta.email;
  return frame(t('Reset your password'), t('We will email you a link that works for one hour.'), [off ? notice(t('Email is not set up on this server yet, so reset links cannot be sent.'), { ico: 'mail' }) : '',
    form([field({ label: t('Email'), name: 'email', type: 'email', autocomplete: 'email', required: true })], t('Send the link'), async (v, f) => { await send('POST', '/auth/forgot', v); mount(f, notice(t('If that email has an account, a link is on its way.'), { ico: 'mail', a: 'move' })); }), html`<p class="center"><a href="/login">${t('Back to sign in')}</a></p>`]);
}
export function reset({ query }) {
  return frame(t('Choose a new password'), '', form([field({ label: t('New password'), name: 'new_password', type: 'password', autocomplete: 'new-password', required: true, hint: t('At least 10 characters. A short sentence works well.') })], t('Save password'), async (v, f) => {
    await send('POST', '/auth/reset', { token: query.get('token') ?? '', ...v });
    mount(f, html`<div class="stack">${notice(t('Your password is changed. Please sign in.'), { ico: 'check', a: 'move' })}<a class="btn primary" href="/login">${t('Sign in')}</a></div>`);
  }));
}
export async function consent({ query }) {
  const token = query.get('token') ?? '', c = await get(`/auth/consent?token=${encodeURIComponent(token)}`, { cache: false });
  const sure = check(t('I am this child’s parent or legal guardian.'), { name: 'sure' });
  const box = html`<div class="stack"><p>${t('{name}, aged {age}, wants to use FitNova. Your approval opens these features:', { name: c.child_name, age: c.age })}</p>
    <ul class="ticks">${['Asking the AI companion questions', 'Uploading photos of food or for their vision board', 'Exercise checks that run on their own device, with no video kept', 'AI explanations of workout videos'].map(x => html`<li>${icon('check')}${t(x)}</li>`)}</ul>
    <p>${t('FitNova never asks a child for their weight, never shows calorie numbers to them, and has no rankings. Keep this link: you can withdraw approval with it at any time.')} <a href="/privacy">${t('Read the privacy notes')}</a></p>${c.status === 'granted' ? notice(t('You have approved these features. You can withdraw that here.'), { ico: 'check', a: 'move' }) : sure}
    <div class="row">${c.status === 'granted' ? '' : html`<button class="btn primary" onclick=${e => decide(e, true)}>${t('Approve')}</button>`}<button class="btn" onclick=${e => decide(e, false)}>${c.status === 'granted' ? t('Withdraw approval') : t('Do not approve')}</button></div></div>`;
  const decide = (e, approve) => act(e, async () => {
    const r = await send('POST', '/auth/consent', { token, approve, confirm_guardian: sure.querySelector('input').checked });
    mount(box, notice(r.status === 'granted' ? t('Thank you. The approved features are open now.') : t('Your answer is saved. Those features stay closed.'), { ico: 'check', a: 'move' }));
  });
  return frame(t('Guardian approval'), '', box, 'wellness');
}
