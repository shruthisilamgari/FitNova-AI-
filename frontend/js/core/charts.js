import { html, raw } from './dom.js';
import { t, num, day as fmtDay } from './i18n.js';
/**
 * One series per chart, thin marks, hairline grid. Hover, touch or arrow keys read any point; "Show table" lists every value.
 * points: [{label, value|null, long?}]  Missing values stay missing: they are never drawn as zero.
 */
const nice = max => {
  if (max <= 0) return 1;
  const p = 10 ** Math.floor(Math.log10(max)), m = max / p;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 4 ? 4 : m <= 5 ? 5 : m <= 8 ? 8 : 10) * p;
};
export function chart({ title, points, kind = 'bar', unit = v => num(v), max, goal, goalLabel, height = 190, digits = 0 }) {
  const known = points.filter(p => p.value != null), H = height, L = 46, R = 14, T = 16, B = 28;
  let W = 640, band = 0;
  const top = nice(Math.max(max ?? 0, goal ?? 0, ...known.map(p => p.value), 1));
  const ph = H - T - B;
  const x = i => L + band * (i + .5), y = v => T + ph * (1 - v / top);
  const ticks = !known.some(p => p.value) ? [0] : [0, .5, 1].map(f => f * top).filter(v => Number.isInteger(v) || top <= 5);
  /** Drawn at its real width, so text and bars keep their size on every screen. */
  function paint() {
    band = (W - L - R) / points.length;
    const every = Math.ceil(points.length / Math.max(3, Math.min(12, Math.floor((W - L - R) / 62))));
    let marks = '';
    if (kind === 'bar') {
      const w = Math.min(24, Math.max(3, band - 4));
      marks = points.map((p, i) => {
        if (!p.value) return '';
        const h = Math.max(3, ph * p.value / top), r = Math.min(4, w / 2, h);
        return `<path class="mark" data-i="${i}" d="M${(x(i) - w / 2).toFixed(1)} ${T + ph}v${(-(h - r)).toFixed(1)}q0-${r} ${r}-${r}h${(w - 2 * r).toFixed(1)}q${r} 0 ${r} ${r}v${(h - r).toFixed(1)}Z"/>`;
      }).join('');
    } else {
      const runs = [];
      points.forEach((p, i) => { if (p.value == null) return; const last = runs.at(-1); if (last && last.at(-1)[2] === i - 1) last.push([x(i), y(p.value), i]); else runs.push([[x(i), y(p.value), i]]); });
      const path = r => r.map(([a, b], i) => `${i ? 'L' : 'M'}${a.toFixed(1)} ${b.toFixed(1)}`).join('');
      marks = runs.map(r => `<path class="area" d="${path(r)}L${r.at(-1)[0].toFixed(1)} ${T + ph}L${r[0][0].toFixed(1)} ${T + ph}Z"/><path class="line" d="${path(r)}"/>`).join('')
        + runs.flatMap((r, k) => r.filter((_, i) => known.length <= 14 || r.length === 1 || (k === runs.length - 1 && i === r.length - 1))).map(([a, b, i]) => `<circle class="dot" data-i="${i}" cx="${a.toFixed(1)}" cy="${b.toFixed(1)}" r="4.500"/>`).join('');
    }
    const goalLine = goal ? `<path class="goal" d="M${L} ${y(goal).toFixed(1)}H${W - R}"/><text class="axis" x="${W - R}" y="${(y(goal) - 6).toFixed(1)}" text-anchor="end">${goalLabel ?? ''}</text>` : '';
    return `${ticks.map(v => `<path class="gridline" d="M${L} ${y(v).toFixed(1)}H${W - R}"/><text class="axis" x="${L - 8}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${v >= 10000 ? num(v / 1000) + 'K' : num(v, digits || (top <= 5 ? 1 : 0))}</text>`).join('')}
        <path class="cross" d="" />${marks}${goalLine}
        ${points.map((p, i) => i % every === 0 ? `<text class="axis" x="${x(i).toFixed(1)}" y="${H - 8}" text-anchor="middle">${p.label.replace(/[<&]/g, '')}</text>` : '').join('')}`;
  }
  const summary = known.length ? t('{title}. Highest {max}, latest {last}.', { title, max: unit(Math.max(...known.map(p => p.value))), last: unit(known.at(-1).value) }) : t('{title}. Nothing logged yet.', { title });
  const box = html`<figure class="chart" tabindex="0" role="group" aria-label=${summary} onpointermove=${e => at(e)} onpointerdown=${e => at(e)} onpointerleave=${() => show(null)} onblur=${() => show(null)} onkeydown=${e => key(e)}>
    <div class="plot"><svg aria-hidden="true" height=${H}></svg><div class="tip" role="status" hidden></div>${known.some(p => p.value) ? '' : html`<p class="none">${t('Nothing logged in this period yet.')}</p>`}</div>
    <details><summary>${t('Show table')}</summary><div class="tablewrap"><table><thead><tr><th scope="col">${t('Day')}</th><th scope="col">${title}</th></tr></thead><tbody>${points.map(p => html`<tr><th scope="row">${p.long ?? p.label}</th><td class="num">${p.value == null ? '–' : unit(p.value)}</td></tr>`)}</tbody></table></div></details>
  </figure>`;
  const tip = box.querySelector('.tip'), svg = box.querySelector('svg');
  let cross, current = null;
  const redraw = () => { svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.innerHTML = paint(); cross = svg.querySelector('.cross'); };
  redraw();
  new ResizeObserver(([e]) => { const w = Math.round(e.contentRect.width); if (w && Math.abs(w - W) > 1) { W = w; redraw(); show(null); } }).observe(svg.parentElement);
  function show(i) {
    current = i;
    box.querySelectorAll('.mark,.dot').forEach(m => m.classList.toggle('dim', i != null && kind === 'bar' && +m.dataset.i !== i));
    tip.hidden = i == null;
    cross.setAttribute('d', i == null ? '' : `M${x(i).toFixed(1)} ${T}V${T + ph}`);
    if (i == null) return;
    const p = points[i];
    tip.replaceChildren(html`<b class="num">${p.value == null ? t('Not logged') : unit(p.value)}</b>`, html`<span>${p.long ?? p.label}</span>`);
    const left = x(i) / W * 100;
    tip.style.left = `${Math.min(84, Math.max(16, left))}%`;
  }
  function at(e) {
    if (e.target.closest('details')) return;
    const r = svg.getBoundingClientRect(), i = Math.floor(((e.clientX - r.left) / r.width * W - L) / band);
    show(i >= 0 && i < points.length ? i : null);
  }
  function key(e) {
    if (e.key === 'Escape') show(null);
    if (e.target !== box || !['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
    e.preventDefault();
    const step = (e.key === 'ArrowRight') === (getComputedStyle(box).direction !== 'rtl') ? 1 : -1;
    show(Math.min(points.length - 1, Math.max(0, (current ?? (step > 0 ? -1 : points.length)) + step)));
  }
  return box;
}
/** Turns daily rows into points, grouping long ranges by week so the bars stay readable. */
export function series(days, pick, how = 'sum') {
  if (days.length <= 45) return days.map(d => ({ label: fmtDay(d.day, days.length <= 7 ? { weekday: 'short' } : { day: 'numeric', month: 'short' }), long: fmtDay(d.day), value: pick(d) }));
  const weeks = [];
  days.forEach((d, i) => { if (i % 7 === 0) weeks.push([]); weeks.at(-1).push(d); });
  return weeks.map(w => {
    const v = w.map(pick).filter(n => n != null), sum = v.reduce((a, b) => a + b, 0);
    return { label: fmtDay(w[0].day, { day: 'numeric', month: 'short' }), long: t('Week from {day}', { day: fmtDay(w[0].day) }), value: v.length ? (how === 'sum' ? sum : sum / v.length) : null };
  });
}
/** A ring for one share of a whole, with the number inside. */
export function ring(share, inside, label) {
  const C = 2 * Math.PI * 42, v = Math.min(1, Math.max(0, share));
  return html`<div class="ring" role="img" aria-label=${label}>${raw(`<svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="42" class="track"/><circle cx="50" cy="50" r="42" class="value" stroke-dasharray="${(v * C).toFixed(1)} ${C.toFixed(1)}" transform="rotate(-90 50 50)" ${v ? '' : 'opacity="0"'}/></svg>`)}<div aria-hidden="true">${inside}</div></div>`;
}
