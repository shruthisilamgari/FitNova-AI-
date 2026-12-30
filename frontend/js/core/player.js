/** The demonstration video of an exercise: vertical, with controls for touch, mouse and keyboard. Never shows an empty player. */
import { html, mount } from './dom.js';
import { icon } from './icons.js';
import { figure } from './figure.js';
import { t, duration } from './i18n.js';
import { areaOf } from './areas.js';

export const clockTime = s => { const n = Number.isFinite(s) && s > 0 ? Math.floor(s) : 0; return `${Math.floor(n / 60)}:${String(n % 60).padStart(2, '0')}`; };

/** Stands where the video will be. While FitNova is being built it also names the file that belongs here. */
const needed = e => html`<div class="player studio need" data-a=${areaOf(e)}><span class="need-ico">${icon('video')}</span><h2>${t('3D video to be added')}</h2><p>${t('The demonstration of {name} will play here once its video file is in place.', { name: t(e.name) })}</p>${e.video_file ? html`<div class="need-file"><span class="small">${t('Add this file:')}</span><code>${e.video_file}</code></div>` : ''}</div>`;

const failed = (e, retry) => html`<div class="player studio need" data-a=${areaOf(e)} role="alert"><span class="need-ico">${icon('alert')}</span><h2>${t('This video did not load')}</h2><p>${t('Check your connection and try again. The written steps still work.')}</p><button class="btn" onclick=${retry}>${icon('refresh')}${t('Try again')}</button></div>`;

export function player(e) {
  if (!e.video) return needed(e);
  const name = t(e.name), video = document.createElement('video');
  // Only the length and the first picture are fetched until someone presses play.
  Object.assign(video, { preload: 'metadata', playsInline: true, src: e.video.poster ? e.video.src : `${e.video.src}#t=0.1` });
  if (e.video.poster) video.poster = e.video.poster;
  video.setAttribute('aria-label', t('Video demonstration of {name}', { name }));
  const button = (key, ico, label, onclick) => html`<button type="button" class="ctl" data-f=${key} aria-label=${label} title=${label} onclick=${onclick}>${icon(ico)}</button>`;
  const start = () => video.play().catch(err => { if (err.name === 'NotSupportedError') broken(); });
  const toggle = () => (video.paused || video.ended ? start() : video.pause());
  const replay = () => { video.currentTime = 0; start(); };
  const full = () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else if (box.requestFullscreen) box.requestFullscreen().catch(() => video.webkitEnterFullscreen?.());
    else video.webkitEnterFullscreen?.(); // iPhone: only the video itself can fill the screen
  };
  const face = (b, ico, label) => { mount(b, icon(ico)); b.setAttribute('aria-label', label); b.title = label; };
  const big = html`<button type="button" class="big-play" tabindex="-1" aria-hidden="true" onclick=${toggle}>${icon('play')}</button>`;
  const pp = button('pp', 'play', t('Play'), toggle), again = button('again', 'refresh', t('Play again from the start'), replay);
  const sound = button('sound', 'sound', t('Turn sound off'), () => { video.muted = !video.muted; }), screen = button('full', 'expand', t('Full screen'), full);
  sound.hidden = true;
  const seek = html`<input type="range" min="0" max="1000" step="1" value="0" aria-label=${t('Position in the video')} oninput=${ev => { if (video.duration) video.currentTime = ev.target.value / 1000 * video.duration; }}>`;
  const time = html`<span class="num time">0:00</span>`;
  const box = html`<div class="player studio" data-a=${areaOf(e)} data-state="paused">${video}${big}<span class="wait" aria-hidden="true"></span><div class="bar">${seek}<div class="ctls">${pp}${again}${time}<span class="grow"></span>${sound}${screen}</div></div></div>`;
  const state = s => { box.dataset.state = s; const on = s === 'playing' || s === 'waiting'; face(pp, on ? 'pause' : 'play', on ? t('Pause') : t('Play')); mount(big, icon(s === 'ended' ? 'refresh' : 'play')); };
  const progress = () => {
    if (!video.isConnected) { video.pause(); return; } // the page was left while it played
    seek.value = video.duration ? Math.round(video.currentTime / video.duration * 1000) : 0;
    seek.style.setProperty('--at', `${seek.value / 10}%`);
    time.textContent = `${clockTime(video.currentTime)} / ${clockTime(video.duration)}`;
    seek.setAttribute('aria-valuetext', time.textContent);
    if (video.mozHasAudio || video.webkitAudioDecodedByteCount || video.audioTracks?.length) sound.hidden = false;
  };
  const broken = () => box.replaceWith(failed(e, ev => ev.target.closest('.player').replaceWith(player(e))));
  video.addEventListener('click', toggle);
  for (const [event, s] of [['playing', 'playing'], ['pause', 'paused'], ['waiting', 'waiting'], ['ended', 'ended']]) video.addEventListener(event, () => state(s === 'paused' && video.ended ? 'ended' : s));
  for (const event of ['timeupdate', 'loadedmetadata', 'seeked']) video.addEventListener(event, progress);
  video.addEventListener('volumechange', () => face(sound, video.muted ? 'mute' : 'sound', video.muted ? t('Turn sound on') : t('Turn sound off')));
  video.addEventListener('error', broken);
  box.addEventListener('fullscreenchange', () => { const on = document.fullscreenElement === box; face(screen, on ? 'shrink' : 'expand', on ? t('Leave full screen') : t('Full screen')); });
  return box;
}

/** The first picture of a video, fetched only when its card comes near the screen. */
function still(v, instead) {
  const el = document.createElement('video');
  Object.assign(el, { muted: true, playsInline: true, preload: 'none', tabIndex: -1 });
  el.addEventListener('error', () => { if (el.src) el.replaceWith(instead()); });
  const eye = new IntersectionObserver(([seen]) => { if (seen.isIntersecting) { eye.disconnect(); el.preload = 'metadata'; el.src = `${v.src}#t=0.1`; } }, { rootMargin: '300px' });
  eye.observe(el);
  return el;
}
/** The picture on a card: the video's own still, or the line drawing with a note that the video is missing. */
export function thumb(e) {
  const drawing = () => figure(e.slug, { play: 'hover' });
  const picture = !e.video ? drawing() : e.video.poster ? html`<img src=${e.video.poster} alt="" loading="lazy" decoding="async" onerror=${ev => ev.target.replaceWith(drawing())}>` : still(e.video, drawing);
  return html`<div class="thumb studio" data-a=${areaOf(e)}>${picture}<span class="thumb-foot">${e.video ? html`<span class="thumb-play">${icon('play')}</span>` : html`<span class="thumb-tag">${icon('video')}${t('No video yet')}</span>`}<span class="thumb-tag">${duration(e.minutes)}</span></span></div>`;
}
