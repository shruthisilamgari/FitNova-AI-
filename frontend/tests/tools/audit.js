/**
 * Walks every page of the signed-in app and reports layout and accessibility problems.
 * Copy this file to frontend/js/_audit.js, open the app, and run: (await import('/js/_audit.js')).default()
 */
export default async function audit(only) {
  const pages = ['', '/fitness', '/nutrition', '/nutrition?view=shopping', '/recipes', '/recipes/palak-paneer', '/workouts', '/workouts/squat', '/companion', '/videos', '/form', '/scanner', '/meals', '/reminders', '/water', '/activity', '/devices', '/progress', '/progress?view=weekly', '/challenges', '/vision', '/profile', '/plans', '/settings'];
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const rgb = c => { const m = c.match(/[\d.]+/g)?.map(Number) ?? [0, 0, 0, 0]; if (c.startsWith('color(srgb')) return [m[0] * 255, m[1] * 255, m[2] * 255, m[3] ?? 1]; return [m[0], m[1], m[2], m[3] ?? 1]; };
  const lum = c => { const f = v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
  const over = (a, b) => [0, 1, 2].map(i => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
  const back = el => { const stack = []; for (let e = el; e; e = e.parentElement) { const s = getComputedStyle(e); if (s.backgroundImage !== 'none') return null; const c = rgb(s.backgroundColor); if (c[3]) stack.push(c); if (c[3] === 1) break; } return stack.reverse().reduce((b, c) => over(c, b), [255, 255, 255, 1]); };
  const seen = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.opacity !== '0' && !e.closest('[hidden],.sr'); };
  const scrolls = e => { for (let p = e.parentElement; p; p = p.parentElement) if (/(auto|scroll|hidden|clip)/.test(getComputedStyle(p).overflowX) && p !== document.body && p !== document.documentElement) return true; return false; };
  const name = e => (e.getAttribute('aria-label') || e.textContent.trim() || e.title || e.querySelector('img')?.alt || (e.getAttribute('aria-labelledby') && document.getElementById(e.getAttribute('aria-labelledby'))?.textContent) || [...(e.labels ?? [])].map(l => l.textContent).join('')).trim();
  const tag = e => `${e.tagName.toLowerCase()}.${(e.getAttribute('class') ?? '').split(' ').slice(0, 2).join('.')} "${(e.textContent || e.getAttribute('aria-label') || '').trim().slice(0, 28)}"`;
  const out = {};
  for (const p of only ?? pages) {
    history.pushState({}, '', `/app${p}`); dispatchEvent(new PopStateEvent('popstate'));
    await wait(950);
    const bad = [], all = [...document.querySelectorAll('#app *')].filter(seen);
    if (document.documentElement.scrollWidth > innerWidth + 1) bad.push(`page is ${document.documentElement.scrollWidth - innerWidth}px too wide: ${all.filter(e => e.getBoundingClientRect().right > innerWidth + 1 && !scrolls(e)).slice(0, 3).map(tag).join(' | ')}`);
    for (const e of all.filter(e => e.matches('button,a[href],input,select,textarea,[role=button],[role=switch],[role=checkbox]'))) {
      if (!name(e) && !e.placeholder) bad.push(`no name: ${tag(e)}`);
      const r = e.getBoundingClientRect(), inText = e.matches('a') && getComputedStyle(e).display === 'inline';
      if (innerWidth < 800 && !inText && (r.height < 32 || r.width < 32) && !e.closest('label')) bad.push(`small ${Math.round(r.width)}x${Math.round(r.height)}: ${tag(e)}`);
    }
    for (const e of all) {
      if (e.closest('svg') || e.closest('[disabled],[aria-disabled=true]') || ![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
      const s = getComputedStyle(e), b = back(e); if (!b) continue;
      const f = over(rgb(s.color), b), [hi, lo] = [lum(f), lum(b)].sort((x, y) => y - x), ratio = (hi + .05) / (lo + .05), px = parseFloat(s.fontSize), big = px >= 24 || (px >= 18.6 && +s.fontWeight >= 700);
      if (ratio < (big ? 3 : 4.5)) bad.push(`contrast ${ratio.toFixed(2)}: ${tag(e)}`);
      if (e.scrollWidth > e.clientWidth + 2 && s.overflowX === 'visible' && s.display !== 'inline' && e.clientWidth) bad.push(`text spills: ${tag(e)}`);
    }
    const ids = [...document.querySelectorAll('[id]')].map(e => e.id), twice = ids.filter((id, i) => ids.indexOf(id) !== i);
    if (twice.length) bad.push(`repeated id ${twice[0]}`);
    if (bad.length) out[p || '/'] = [...new Set(bad)].slice(0, 9);
  }
  return out;
}
