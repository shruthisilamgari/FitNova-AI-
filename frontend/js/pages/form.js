import { html, live, mount } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { figure } from '../core/figure.js';
import { t, num, when } from '../core/i18n.js';
import { get, send } from '../core/api.js';
import { act, card, choices, head, meter, notice, petal, toast } from '../core/ui.js';
import { MOVES, STATUS, BONES, Tracker } from '../core/pose.js';
import { openGuide } from '../core/exercise.js';

const MODEL = 'https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task';
let detector = null;
/** The library ships with FitNova; the small pose model is fetched from Google once and then kept by the browser. */
async function loadDetector() {
  if (detector) return detector;
  const { PoseLandmarker, FilesetResolver } = await import('/vendor/mediapipe/vision_bundle.mjs');
  const files = await FilesetResolver.forVisionTasks('/vendor/mediapipe');
  const make = delegate => PoseLandmarker.createFromOptions(files, { baseOptions: { modelAssetPath: MODEL, delegate }, runningMode: 'VIDEO', numPoses: 1 });
  try { detector = await make('GPU'); } catch { detector = await make('CPU'); }
  return detector;
}
const CAMERA_ERROR = { NotAllowedError: 'The camera is blocked. Allow it for FitNova in your browser’s site settings, then try again.', NotFoundError: 'No camera was found on this device.', NotReadableError: 'Another app is using the camera. Close it and try again.' };
const clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;

export default async function form({ query, onLeave }) {
  let history = await get('/form-checks');
  let move = MOVES[query.get('movement')] ? query.get('movement') : 'squat', mode = 'ready', back = false, result = null, stop = () => {};
  onLeave(() => stop());

  async function start(e, file) {
    await act(e, async () => {
      const video = html`<video playsinline muted></video>`;
      let stream = null, url = '';
      if (file) { url = URL.createObjectURL(file); video.src = url; } else {
        try { stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: back ? 'environment' : 'user', width: { ideal: 960 }, height: { ideal: 720 } } }); } catch (err) { toast(t(CAMERA_ERROR[err.name] ?? 'The camera could not start.'), { ico: 'camera', ms: 7000 }); return; }
        video.srcObject = stream;
      }
      let live2 = true;
      const release = () => { live2 = false; stream?.getTracks().forEach(x => x.stop()); video.pause(); video.removeAttribute('src'); video.srcObject = null; if (url) URL.revokeObjectURL(url); };
      stop = release;
      let model;
      try { model = await loadDetector(); } catch (err) { console.warn(err); release(); toast(t('The pose model could not load. It needs an internet connection the first time.'), { ico: 'offline', ms: 7000 }); return; }
      await video.play().catch(() => {});
      mode = 'live'; page.update();
      run(video, model, release, () => live2, !file && !back);
    });
  }

  function run(video, model, release, alive, mirror) {
    const canvas = document.createElement('canvas'), ctx = canvas.getContext('2d'), tracker = new Tracker(move), m = MOVES[move];
    const said = html`<div class="verdict" role="status" aria-live="polite"></div>`, count = html`<p class="count num"></p>`, sure = html`<div></div>`;
    const stage = html`<div class=${`camera ${mirror ? 'mirror' : ''}`}>${video}${canvas}</div>`;
    const end = () => { release(); result = tracker.summary(); mode = 'done'; page.update(); };
    stop = () => { release(); };
    mount(page.querySelector('#stage'), html`<div class="stack">${stage}<div class="live-row">${said}<div class="center">${count}<span class="small muted">${m.reps ? t('Repetitions') : t('Time held')}</span></div></div>${sure}<button class="btn primary wide" onclick=${end}>${icon('stop')}${t('Stop and see my notes')}</button></div>`);
    video.onended = end;
    const css = getComputedStyle(document.documentElement), color = { aligned: css.getPropertyValue('--mint'), posture: css.getPropertyValue('--mango') };
    let shown = '', lastTime = -1, lastSure = 0;
    const frame = now => {
      if (!alive()) return;
      if (!stage.isConnected) { release(); return; }
      if (video.videoWidth && video.currentTime !== lastTime) {
        lastTime = video.currentTime;
        if (canvas.width !== video.videoWidth) { canvas.width = video.videoWidth; canvas.height = video.videoHeight; stage.style.aspectRatio = `${canvas.width}/${canvas.height}`; }
        let points = null;
        try { points = model.detectForVideo(video, now).landmarks?.[0] ?? null; } catch (err) { console.warn(err); }
        const r = tracker.add(points, canvas.width / canvas.height, now);
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        if (points) {
          const W = canvas.width, H = canvas.height, tone = color[r.status] || css.getPropertyValue('--lilac');
          ctx.lineCap = 'round'; ctx.lineWidth = Math.max(4, W / 130); ctx.strokeStyle = tone; ctx.fillStyle = '#fff';
          for (const [a, b] of BONES) if (Math.min(points[a].visibility, points[b].visibility) > .5) { ctx.beginPath(); ctx.moveTo(points[a].x * W, points[a].y * H); ctx.lineTo(points[b].x * W, points[b].y * H); ctx.stroke(); }
          for (const i of new Set(BONES.flat())) if (points[i].visibility > .5) { ctx.beginPath(); ctx.arc(points[i].x * W, points[i].y * H, Math.max(3, W / 190), 0, 7); ctx.fill(); }
        }
        const key = r.status + (r.tips[0] ?? '');
        if (key !== shown) { shown = key; const [text, a, ico] = STATUS[r.status]; said.dataset.a = a; mount(said, html`${petal(ico, { a, size: 46 })}<div><b>${t(text)}</b>${r.tips[0] ? html`<br><span>${t(r.tips[0])}</span>` : ''}</div>`); }
        count.textContent = m.reps ? num(tracker.reps) : clock(tracker.held);
        if (now - lastSure > 500) { lastSure = now; const pct = Math.round(r.confidence * 100); mount(sure, html`<div class="stack" style="--g:4px"><span class="small muted">${t('How clearly I can see you: {n}%', { n: num(pct) })}</span>${meter(r.confidence, `${pct}%`)}</div>`); }
      }
      requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }

  const ready = () => {
    const m = MOVES[move];
    return html`<div class="stack"><div class="stage" data-a="ai">${figure(m.slug, { label: t('Animated drawing of {name}', { name: t(m.name) }) })}</div>
      <ol class="steps"><li><span>${m.view === 'side' ? t('Stand your device at hip height and turn sideways to it.') : t('Stand your device at hip height and face it.')}</span></li><li><span>${t('Step back until your whole body is in the picture.')}</span></li><li><span>${t('Move slowly. Stop if anything hurts.')}</span></li></ol>
      <div class="row"><button class="btn primary big" onclick=${start}>${icon('camera')}${t('Start camera')}</button><label class="btn" tabindex="0">${icon('video')}${t('Use a video file')}<input type="file" accept="video/*" class="sr" tabindex="-1" onchange=${e => e.target.files[0] && start(null, e.target.files[0])}></label></div>
      ${navigator.maxTouchPoints ? html`<label class="check"><input type="checkbox" checked=${back} onchange=${e => { back = e.target.checked; }}><span>${t('Use the back camera')}</span></label>` : ''}
      ${notice(html`<b>${t('Your picture stays here.')}</b> ${t('It is studied inside this browser while the camera is on. Nothing is recorded, uploaded or kept. The pose model itself is downloaded from Google the first time.')}`, { ico: 'lock', a: 'move' })}</div>`;
  };
  const done = () => {
    const m = MOVES[move], r = result, much = m.reps ? t('{n} repetitions', { n: num(r.reps) }) : clock(r.seconds);
    return html`<div class="stack">${r.enough ? html`<div class="row nowrap">${petal(r.tips.length ? 'alert' : 'check', { a: r.tips.length ? 'challenge' : 'move', size: 64 })}<div><h2>${r.tips.length ? t('A few things to try') : t('Movement looks aligned')}</h2><p class="muted">${t(m.name)} · ${much}</p></div></div>${r.tips.length ? html`<ul class="points">${r.tips.map(x => html`<li>${t(x)}</li>`)}</ul>` : html`<p>${t('None of the things FitNova looks for came up often. A coach would notice more than this check can.')}</p>`}` : html`<div class="row nowrap">${petal('info', { a: 'ai', size: 64 })}<div><h2>${t('Unable to assess this movement confidently')}</h2><p class="muted">${t('Your body was not clear in enough of the pictures. Try more light and stand further back.')}</p></div></div>`}
      <p class="small muted">${t('Average visibility: {n}%', { n: num(r.visibility * 100) })}</p>
      <div class="row">${r.enough ? html`<button class="btn primary" onclick=${e => act(e, async () => { await send('POST', '/form-checks', { movement: move, reps: r.reps, seconds: r.seconds, visibility: r.visibility, observations: r.tips }); history = await get('/form-checks'); mode = 'ready'; page.update(); toast(t('Notes saved. No video was kept.')); })}>${t('Save these notes')}</button>` : ''}<button class="btn" onclick=${() => { mode = 'ready'; page.update(); }}>${icon('refresh')}${t('Check again')}</button>${m.slug ? html`<button class="btn quiet" onclick=${() => openGuide(m.slug, t(m.name))}>${t('How to do this')}</button>` : ''}</div></div>`;
  };
  const page = live(() => html`<div class="stack" style="--g:18px" data-a="ai">${head({ title: t('AI Workout Form Detective'), text: t('Follows your joints with MediaPipe and compares a few angles with simple rules. It is a mirror with hints, not a coach or a medical check.') })}
    <div class="split"><section class="card"><div id="stage">${mode === 'done' ? done() : ready()}</div></section>
    <aside class="stack">${card(t('Choose a movement'), html`<div class="move-pick">${choices({ options: Object.entries(MOVES).map(([k, m]) => [k, t(m.name)]), value: move, onChange: v => { stop(); move = v; mode = 'ready'; page.update(); } })}</div>`)}
      ${card(t('Past checks'), history.length ? html`<ul class="list">${history.map(h => html`<li><div class="grow"><b>${t(MOVES[h.movement]?.name ?? h.movement)}</b> · ${h.reps ? t('{n} repetitions', { n: num(h.reps) }) : clock(h.seconds)}<br><span class="small muted">${when(h.created_at)}</span>${h.observations.length ? html`<ul class="points small">${h.observations.map(o => html`<li>${t(o)}</li>`)}</ul>` : html`<br><span class="tag" data-a="move">${icon('check')}${t('Looked aligned')}</span>`}</div></li>`)}</ul>` : html`<p class="muted">${t('Notes you save will be listed here.')}</p>`)}</aside></div></div>`);
  return page;
}
