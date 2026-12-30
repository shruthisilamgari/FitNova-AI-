import { html, mount } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { bloom } from '../core/bloom.js';
import { dish } from '../core/dish.js';
import { figure } from '../core/figure.js';
import { t, LANGUAGES, language, setLanguage } from '../core/i18n.js';
import { send, get } from '../core/api.js';
import { act, petal } from '../core/ui.js';
import { render } from '../core/router.js';
import { applyTheme, isDark } from '../core/theme.js';
import { installBox } from '../core/install.js';

export async function tryDemo(e) {
  await act(e, async () => {
    await send('POST', `/auth/demo?timezone=${encodeURIComponent(Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Kolkata')}&language=${language()}`);
    await (await import('../main.js')).signedIn();
  });
}
export const languagePicker = () => html`<label class="lang"><span class="sr">${t('Language')}</span>${icon('globe')}<select onchange=${async e => { await setLanguage(e.target.value); render(); }}>${Object.entries(LANGUAGES).map(([k, v]) => html`<option value=${k} selected=${k === language()}>${v}</option>`)}</select></label>`;
export const publicTop = () => {
  const el = html`<header class="ptop"><a class="brand" href="/" aria-label="FitNova AI">${bloom()}<span>FitNova <small>AI</small></span></a><div class="row nowrap end">${languagePicker()}<button class="icon-btn" aria-label=${t('Switch between light and dark')} onclick=${function () { applyTheme(isDark() ? 'light' : 'dark'); mount(this, icon(isDark() ? 'sun' : 'moon')); }}>${icon(isDark() ? 'sun' : 'moon')}</button></div></header>`;
  return el;
};

export default async function landing() {
  const books = await get('/meta').then(m => m.catalogue.books).catch(() => null);
  const day = [['move', 'squat', t('A plan that fits your day'), t('Choose home, gym, outdoors or a mix. Set your days and minutes, then swap any exercise you do not like.')],
    ['wellness', 'tree-pose', t('Yoga and breathing, step by step'), t('Every pose shows the starting position, when to breathe in and out, and an easier version.')],
    ['move', 'walk-run', t('Your sport counts too'), t('Badminton, cricket, swimming, dancing or a walk to school. Fifteen activities add to your week.')]];
  return html`<div class="public">${publicTop()}
    <section class="hero"><div class="stack" style="--g:20px"><h1>${t('Feel Good.')}<br>${t('Move Bright.')}<br>${t('Live Better.')}</h1>
      <p class="lead">${t('FitNova plans your movement, meals and small daily habits, for ages 10 to 60 and beyond.')}</p>
      <div class="row"><a class="btn primary big" href="/register">${t('Create my account')}</a><button class="btn big" onclick=${tryDemo}>${t('Explore the demo')}</button></div>
      <p class="small on-page">${t('Already a member?')} <a href="/login">${t('Sign in')}</a></p>${installBox()}</div>
      <div class="hero-art" aria-hidden="true"><div class="hero-bloom">${bloom({ animate: true, spin: true })}</div>
        <div class="orbit o1" data-a="move">${figure('tree-pose')}</div><div class="orbit o2">${dish('bowl:#F6CB58:carrot,pea,leaf,tomato')}</div><div class="orbit o3" data-a="ai">${figure('free-dance')}</div><div class="orbit o4">${dish('glass:#FF8F87:mint')}</div></div></section>
    <section class="band"><h2>${t('One flower for your whole day')}</h2><p class="lead">${t('Each petal opens as you move, eat, drink water, join a challenge, learn something new and check in with yourself. No scores to beat and nobody to compare with.')}</p>
      <ul class="petal-row">${[['move', 'dumbbell', t('Move')], ['nutrition', 'bowl', t('Meals')], ['wellness', 'drop', t('Water')], ['challenge', 'trophy', t('Challenge')], ['ai', 'book', t('Learn')], ['main', 'smile', t('Check in')]].map(([a, i, l]) => html`<li>${petal(i, { a, size: 62 })}<b>${l}</b></li>`)}</ul></section>
    <section class="wide-sec"><h2>${t('Movement for where you are')}</h2><div class="grid" style="--min:270px">${day.map(([a, slug, title, text]) => html`<article class="card tint" data-a=${a}>${figure(slug)}<h3>${title}</h3><p>${text}</p></article>`)}</div></section>
    <section class="wide-sec"><h2>${t('Three recipe books, 93 recipes')}</h2><div class="grid" style="--min:270px">${[['veg', 'round:4:#FFFDF5:leaf', 'move'], ['protein', 'bowl:#EBC46A:chicken,pea,leaf', 'nutrition'], ['plant', 'jar:#FBF8F0,#B9A2F5:berry,coconut', 'ai']].map(([k, art, a]) => html`<article class="card tint" data-a=${a}>${dish(art)}<h3>${t(books?.[k]?.title ?? '')}</h3><p>${t(books?.[k]?.summary ?? '')}</p></article>`)}</div></section>
    <section class="wide-sec split even"><article class="card" data-a="ai"><header>${petal('chat', { a: 'ai' })}<h2 class="grow">${t('An AI companion that shows its sources')}</h2></header><p>${t('Ask how to do a pose, what to cook, or how to pick up after a missed week. Answers link to the FitNova exercise or recipe they came from, in five languages.')}</p></article>
      <article class="card" data-a="wellness"><header>${petal('shield', { a: 'wellness' })}<h2 class="grow">${t('Private by design')}</h2></header><p>${t('Camera checks run on your own device and no footage is kept. Under 18, FitNova never asks for weight, never counts calories, and asks a guardian first.')} <a href="/privacy">${t('How we handle your data')}</a></p></article></section>
    <footer class="pfoot"><span>FitNova AI</span><a href="/privacy">${t('Privacy')}</a><span>${t('General wellness information, not medical advice.')}</span></footer></div>`;
}
