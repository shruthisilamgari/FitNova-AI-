import { html, mount, $ } from './dom.js';
import { icon } from './icons.js';
import { t, listOf, language } from './i18n.js';
import { stream, get, message } from './api.js';
import { state, cat } from './store.js';
import { oops } from './ui.js';

/** Turns the small set of marks that models use (paragraphs, bold, lists) into elements. Everything else stays plain text. */
export function rich(text) {
  const out = [];
  const inline = s => s.split(/(\*\*[^*]+\*\*)/).map(p => (/^\*\*.+\*\*$/.test(p) ? html`<b>${p.slice(2, -2)}</b>` : p));
  let list = null;
  for (const line of text.split('\n')) {
    const item = /^\s*(?:([-*•])|(\d+)[.)])\s+(.*)$/.exec(line);
    if (item) {
      const tag = item[1] ? 'UL' : 'OL';
      if (list?.tagName !== tag) { list = document.createElement(tag); out.push(list); }
      list.append(html`<li>${inline(item[3])}</li>`);
    } else if (line.trim()) { list = null; out.push(html`<p>${inline(line.replace(/^#+\s*/, ''))}</p>`); }
  }
  return out;
}
const STARTERS = () => (state.me?.is_minor
  ? ['How do I do a squat?', 'What is a good snack after sport?', 'Help me feel calm before a match', 'How do I use the water tracker?']
  : ['How do I perform this exercise?', 'Explain this yoga posture and breathing.', 'What vegetarian meal can I prepare today?', 'Can I replace rice with another ingredient?', 'How do I use the water tracker?', 'I missed my planned workout. Help me adjust.', 'What does this progress graph mean?', 'Help me find a home routine.']);

function footer(m) {
  const who = m.provider === 'library' ? t('From the FitNova library. No AI model answered.') : m.provider === 'safety' ? t('FitNova safety note') : t('AI answer. It can be wrong.');
  return html`<footer>${m.allergens?.length ? html`<span class="tag" data-a="main">${icon('alert')}${t('Mentions {items}, which your profile avoids.', { items: listOf(m.allergens.map(a => cat('allergens', a))) })}</span>` : ''}${(m.sources ?? []).slice(0, 3).map(s => html`<a href=${s.link}>${t(s.title)}</a>`)}<span>${who}</span></footer>`;
}
const Speech = globalThis.SpeechRecognition ?? globalThis.webkitSpeechRecognition;

/** The conversation itself. It is used by the floating panel and by the full page. */
export function chatView({ conversation = null, ask = '', onStart, onLink } = {}) {
  let id = conversation, stop = null;
  const log = html`<div class="log" role="log" aria-live="polite" aria-label=${t('Conversation')} onclick=${e => e.target.closest('a') && onLink?.()}></div>`;
  const input = html`<textarea rows="1" maxlength="2000" aria-label=${t('Your question')} placeholder=${t('Ask about movement, food or the app')} oninput=${grow} onkeydown=${e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } }}></textarea>`;
  const button = html`<button class="icon-btn" style="background:var(--lilac);color:var(--on-color)" aria-label=${t('Send')} onclick=${() => (stop ? stop.abort() : send())}>${icon('send')}</button>`;
  const mic = Speech ? html`<button class="icon-btn" aria-label=${t('Speak your question')} title=${t('Your browser turns speech into text, sometimes on its own servers.')} onclick=${listen}>${icon('mic')}</button>` : '';
  const view = html`<div class="chat">${log}<div class="ask">${mic}${input}${button}</div><p class="fine">${t('General wellness information, not medical advice.')}</p></div>`;
  const toEnd = () => { log.scrollTop = log.scrollHeight; };
  function grow() { input.style.height = 'auto'; input.style.height = `${Math.min(140, input.scrollHeight + 3)}px`; }
  function welcome() {
    const ai = state.meta?.ai?.text;
    mount(log, html`<div class="msg"><p>${t('Hi {name}! Ask me about workouts, yoga, breathing, recipes or how to use FitNova.', { name: state.me.profile.full_name.split(' ')[0] })}</p>${ai ? '' : html`<p class="small">${t('No AI model is connected yet, so answers come straight from the FitNova library.')}</p>`}</div><div class="chips" data-a="ai">${STARTERS().map(q => html`<button class="chip" style="white-space:normal;text-align:start" onclick=${() => send(t(q))}>${t(q)}</button>`)}</div>`);
  }
  const bubble = m => html`<div class=${`msg ${m.role === 'user' ? 'me' : ''}`}>${m.role === 'user' ? m.content : rich(m.content)}${m.role === 'assistant' ? footer(m) : ''}</div>`;
  async function open(next) {
    id = next;
    if (!id) { welcome(); return; }
    try { const c = await get(`/ai/conversations/${id}`); mount(log, c.messages.map(bubble)); toEnd(); } catch (e) { oops(e); welcome(); id = null; }
  }
  async function send(q = input.value) {
    const text = q.trim();
    if (!text || stop) return;
    if (!id && !log.querySelector('.me')) log.replaceChildren();
    input.value = ''; grow();
    let answer = '';
    log.append(bubble({ role: 'user', content: text }));
    const wait = html`<div class="msg"><div class="typing" aria-label=${t('FitNova is typing')}><i></i><i></i><i></i></div></div>`;
    log.append(wait); toEnd();
    const slow = setTimeout(() => { if (!answer) { wait.append(html`<p class="small">${t('Still thinking. A model running on this server can take a minute to wake up.')}</p>`); toEnd(); } }, 9000);
    stop = new AbortController();
    mount(button, icon('stop')); button.setAttribute('aria-label', t('Stop'));
    let sources = [], end = null, frame = 0;
    const paint = () => { frame = 0; if (answer) mount(wait, rich(answer)); toEnd(); };
    try {
      await stream('/ai/chat', { message: text, conversation_id: id }, line => {
        if (line.type === 'start') { if (!id) { id = line.conversation_id; onStart?.(id); } sources = line.sources; }
        else if (line.type === 'text') { answer += line.text; frame ||= requestAnimationFrame(paint); }
        else end = line;
      }, stop.signal);
      cancelAnimationFrame(frame);
      if (end?.type === 'done') { mount(wait, [rich(answer), footer({ ...end, sources: end.provider === 'safety' ? [] : sources })]); }
      else mount(wait, [rich(answer), html`<p class="small strong">${t(end?.message ?? 'The answer stopped early. Please try again.')}</p>`]);
    } catch (e) {
      cancelAnimationFrame(frame);
      if (e.name === 'AbortError') mount(wait, [rich(answer), html`<footer>${t('Stopped')}</footer>`]);
      else { wait.remove(); if (!input.value) input.value = text; if (['plan_required', 'guardian_needed'].includes(e.code)) oops(e); else log.append(html`<div class="msg"><p>${message(e)}</p></div>`); }
    } finally {
      clearTimeout(slow); stop = null; mount(button, icon('send')); button.setAttribute('aria-label', t('Send')); toEnd();
    }
  }
  function listen() {
    const r = new Speech();
    r.lang = { en: 'en-IN', hi: 'hi-IN', te: 'te-IN', fr: 'fr-FR', es: 'es-ES' }[language()];
    r.interimResults = true;
    mic.style.background = 'var(--coral)';
    r.onresult = e => { input.value = [...e.results].map(x => x[0].transcript).join(' '); grow(); };
    r.onerror = () => {};
    r.onend = () => { mic.style.background = ''; input.focus(); };
    r.start();
  }
  view.open = open;
  open(id).then(() => { if (ask) send(ask); else if (matchMedia('(pointer:fine)').matches) $('textarea', view)?.focus({ preventScroll: true }); });
  return view;
}
