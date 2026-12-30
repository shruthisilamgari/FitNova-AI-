import { html } from '../core/dom.js';
import { t } from '../core/i18n.js';
import { publicTop } from './landing.js';
const PARTS = [
  ['What FitNova stores', ['Your account details, your choices during setup, and what you log: workouts, meals, water, steps, moods and board items.', 'Your password is stored only as a one-way hash. The menstrual journal is encrypted before it is saved.', 'Recent pages and unsent changes are kept in this browser so the app works offline. Signing out removes them.']],
  ['What goes to AI services', ['When an AI model is connected, your question, recent messages and a short summary of your preferences are sent to it. Your name and email are not.', 'Turn off “Use my profile for AI answers” in Settings to leave that summary out. Allergies are always included so suggestions stay safe.', 'Food photos and video clips are sent only when you ask for a scan or an explanation.']],
  ['Camera and photos', ['The form check runs on your own device. Only the movement name, counts and short tips are saved, never video.', 'Uploaded photos have their location data removed, are visible only to you, and can be deleted at any time.', 'FitNova never judges body shape, body fat or health from a photo.']],
  ['If you are under 18', ['A parent or guardian must approve AI features, uploads and connected devices, and can withdraw approval with the same link.', 'We never ask for weight, never show calorie numbers, and there are no rankings or public profiles.']],
  ['Your control', ['Download everything we hold about you, or delete your account and all its data, from Settings.', 'FitNova uses one sign-in cookie. There are no advertising or tracking cookies.']],
  ['Good to know', ['FitNova gives general wellness information. It does not diagnose or treat any condition. If something hurts or worries you, please talk to a doctor.']],
];
export default function privacy() {
  return html`<div class="public">${publicTop()}<main class="prose"><h1 tabindex="-1">${t('How we handle your data')}</h1>${PARTS.map(([title, lines]) => html`<section><h2>${t(title)}</h2><ul>${lines.map(l => html`<li>${t(l)}</li>`)}</ul></section>`)}<p><button class="btn" onclick=${() => (history.length > 1 ? history.back() : location.assign('/'))}>${t('Back')}</button></p></main></div>`;
}
