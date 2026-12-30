import { raw } from './dom.js';
/** Draws a plate of food from a short description such as "bowl:#F2C14E:leaf,tomato". Every recipe has one. */
const mix = (hex, amt) => {
  const n = parseInt(hex.slice(1), 16), to = amt < 0 ? 0 : 255, a = Math.abs(amt);
  return '#' + [n >> 16, n >> 8 & 255, n & 255].map(c => Math.round(c + (to - c) * a).toString(16).padStart(2, '0')).join('');
};
const LEAF = 'M0 6C-6 2-5-5 0-8 5-5 6 2 0 6Z';
const TOP = {
  leaf: '<path d="' + LEAF + '" fill="#5FAE5B"/><path d="M0 5V-5" stroke="#3F8745" stroke-width="1"/>',
  mint: '<path d="' + LEAF + '" fill="#4FB58A" transform="rotate(-25)"/><path d="' + LEAF + '" fill="#7ACBA5" transform="translate(4 1) rotate(35) scale(.8)"/>',
  onion: '<ellipse rx="6" ry="4.500" fill="none" stroke="#C77BA8" stroke-width="2.200"/><ellipse rx="2.500" ry="1.800" fill="none" stroke="#E3B2D0" stroke-width="1.500"/>',
  tomato: '<circle r="6" fill="#E95F4C"/><circle r="4" fill="#F48A73"/><path d="M0-3V3M-3 0H3" stroke="#E95F4C" stroke-width="1.300"/>',
  carrot: '<circle r="5" fill="#F28C38"/><circle r="2.200" fill="#F9B26D"/>', pea: '<circle r="4" fill="#79BE55"/><circle cx="-1.200" cy="-1.200" r="1.200" fill="#B5E097"/>', corn: '<rect x="-3.500" y="-3" width="7" height="6" rx="2.500" fill="#F6C93F"/>',
  paneer: '<rect x="-6" y="-5" width="12" height="10" rx="2" fill="#FFF7E2" stroke="#E7D3A6"/>', tofu: '<rect x="-6" y="-5" width="12" height="10" rx="2.500" fill="#F4E8CC" stroke="#D9BE88"/>', chicken: '<path d="M-7 1C-7-6 3-7 7-2 9 3 2 7-3 6-6 5-7 4-7 1Z" fill="#D98B4E"/><path d="M-3-1 2 2M0-4l3 3" stroke="#A95F2C" stroke-width="1.300"/>',
  fish: '<path d="M-10 0C-5-7 5-7 9 0 5 7-5 7-10 0Z" fill="#E9A06B"/><path d="M8 0l6-5v10Z" fill="#D9854C"/><path d="M-3-4Q-1 0-3 4M2-4Q4 0 2 4" stroke="#C8713B" fill="none"/>', egg: '<ellipse rx="8" ry="6.500" fill="#FFFEF8" stroke="#EADFC8"/><circle r="3.300" fill="#F7B733"/>',
  lemon: '<circle r="6" fill="#F8DE5B"/><circle r="4.300" fill="#FFF3A8"/><path d="M0-4V4M-4 0H4M-2.800-2.800 2.800 2.800M2.800-2.800-2.800 2.800" stroke="#F8DE5B"/>', seed: '<ellipse rx="2.200" ry="1.300" fill="#FFF3D6" stroke="#C9A868" stroke-width=".6" transform="rotate(30)"/><ellipse cx="4" cy="2" rx="2.200" ry="1.300" fill="#5B4636" transform="rotate(-20)"/>',
  nut: '<ellipse rx="5" ry="3.300" fill="#C98F57" transform="rotate(25)"/><path d="M-3-1.500 3 1.500" stroke="#9A6534" stroke-width="1"/>', berry: '<circle r="4.500" fill="#6C78D6"/><circle r="1.600" fill="#4654B5"/>', banana: '<circle r="6" fill="#FBE7A1" stroke="#EBCB62" stroke-width="1.500"/><circle r="1" fill="#A98742"/>', mango: '<rect x="-5" y="-5" width="10" height="10" rx="3" fill="#FFB52E"/>',
  coconut: '<path d="M-6 2Q0-7 6 2" stroke="#fff" stroke-width="3.500" fill="none" stroke-linecap="round"/><path d="M-6 3Q0-6 6 3" stroke="#C9A37A" stroke-width=".8" fill="none"/>', chilli: '<path d="M-7-2C-2-5 5-3 8 4 2 4-5 3-7-2Z" fill="#DE4437"/><path d="M-7-2-10-5" stroke="#4E9A49" stroke-width="2" stroke-linecap="round"/>', capsicum: '<path d="M-6-3Q0 7 6-3" fill="none" stroke="#E5533D" stroke-width="3.500" stroke-linecap="round"/>',
  cucumber: '<circle r="6" fill="#CDEBA9" stroke="#5FA755" stroke-width="1.800"/><path d="M0-2.500v1M2 1.500l-.8-.5M-2 1.500l.8-.5" stroke="#8DC36F" stroke-linecap="round"/>', drumstick: '<rect x="-9" y="-2.200" width="18" height="4.400" rx="2.200" fill="#6E9F45" transform="rotate(-25)"/>', bean: '<path d="M-5 1C-5-4 5-4 5 1 4 4 2 2 0 2S-4 4-5 1Z" fill="#8C3B3B"/>', chickpea: '<circle r="4.300" fill="#E8C07A"/><path d="M-1-3Q1-1 0 1" stroke="#C4954A" fill="none"/>',
  broccoli: '<path d="M-1.500 2h3v6h-3Z" fill="#9CCB74"/><circle cx="-4" r="4" fill="#4F9A4B"/><circle cx="4" r="4" fill="#4F9A4B"/><circle cy="-3.500" r="4.500" fill="#61B05A"/>', cabbage: '<path d="M-7 2Q-3-7 2-3 8-6 7 3 1 6-7 2Z" fill="#BFE3A1"/><path d="M-4 1Q0-3 5 1" stroke="#8FC46E" fill="none"/>', avocado: '<path d="M0-8C5-4 7 1 5 5 2 9-4 9-6 5-7 1-4-4 0-8Z" fill="#CFE38A" stroke="#5E8C3A" stroke-width="1.600"/><circle cy="2.500" r="2.800" fill="#8A5A34"/>',
};
/** Even, repeatable scatter on an ellipse (golden angle), so the same recipe always looks the same. */
function scatter(names, cx, cy, rx, ry, count, size = 1) {
  const list = (names ?? []).filter(n => TOP[n]);
  if (!list.length) return '';
  let out = '';
  for (let i = 0; i < count; i++) {
    const r = Math.sqrt((i + .6) / count), a = i * 2.39996 + .6;
    out += `<g transform="translate(${(cx + Math.cos(a) * r * rx).toFixed(1)} ${(cy + Math.sin(a) * r * ry).toFixed(1)}) rotate(${(i * 67) % 360}) scale(${size})">${TOP[list[i % list.length]]}</g>`;
  }
  return out;
}
const one = (name, x, y, s = 1, r = 0) => TOP[name] ? `<g transform="translate(${x} ${y}) rotate(${r}) scale(${s})">${TOP[name]}</g>` : '';
const plate = '<ellipse cx="80" cy="96" rx="66" ry="30" fill="#5B4A6B" opacity=".12"/><ellipse cx="80" cy="88" rx="66" ry="31" fill="#fff"/><ellipse cx="80" cy="86" rx="52" ry="23" fill="#F4EEF6"/>';
const glass = (x, w, top, h, body, extra = '') => `<path d="M${x - w} ${top}h${2 * w}l-${w * .2} ${h}q-1 6-8 6h-${1.6 * w - 16}q-7 0-8-6Z" fill="#fff" opacity=".6"/><path d="M${x - w + 3} ${top + 12}h${2 * w - 6}l-${w * .18} ${h - 15}q-1 5-7 5h-${1.64 * w - 20}q-6 0-7-5Z" fill="${body}"/>${extra}<path d="M${x - w + 7} ${top + 16}l3 ${h - 30}" stroke="#fff" stroke-width="4" stroke-linecap="round" opacity=".55"/>`;

const SHAPES = {
  round(p) {
    const n = +p[0] || 1, c = p[1], tops = p[2]?.split(',');
    const at = { 1: [[80, 84, 1.8]], 2: [[64, 82, 1.35], [96, 88, 1.35]], 3: [[60, 80, 1.1], [100, 80, 1.1], [80, 94, 1.1]], 4: [[58, 78, 1], [90, 74, 1], [70, 94, 1], [104, 90, 1]] }[Math.min(n, 4)];
    return plate + at.map(([x, y, s]) => `<g transform="translate(${x} ${y}) scale(${s})"><ellipse cy="5" rx="19" ry="10" fill="${mix(c, -.22)}"/><ellipse rx="19" ry="11" fill="${c}"/><ellipse cy="-2" rx="13" ry="6" fill="${mix(c, .35)}" opacity=".6"/></g>`).join('') + scatter(tops, 80, 84, n === 1 ? 24 : 34, n === 1 ? 10 : 13, n === 1 ? 7 : 6, .85);
  },
  fold([c, tops]) {
    return plate + `<path d="M22 92Q40 44 104 52q34 8 36 34-30 22-74 22Q30 108 22 92Z" fill="${mix(c, -.18)}"/><path d="M24 86Q44 42 106 50q30 8 32 30-34 18-70 18-34 0-44-12Z" fill="${c}"/><path d="M36 82Q58 54 104 58M46 90Q74 66 124 72" stroke="${mix(c, -.2)}" stroke-width="2.500" fill="none" opacity=".55" stroke-linecap="round"/>` + scatter(tops?.split(','), 84, 90, 38, 9, 6, .9);
  },
  bowl([c, tops]) {
    return `<ellipse cx="80" cy="118" rx="48" ry="9" fill="#5B4A6B" opacity=".14"/><path d="M18 66h124c0 32-22 52-46 54H64C40 118 18 98 18 66Z" fill="#fff"/><path d="M18 66h124c0 7-1 13-3 19H21c-2-6-3-12-3-19Z" fill="var(--a,#B9A2F5)" opacity=".55"/><ellipse cx="80" cy="66" rx="62" ry="22" fill="#fff"/><ellipse cx="80" cy="67" rx="55" ry="18" fill="${mix(c, -.12)}"/><ellipse cx="80" cy="69" rx="53" ry="16" fill="${c}"/>` + scatter(tops?.split(','), 80, 67, 40, 10, 9);
  },
  rice([c, tops]) {
    let grains = '';
    for (let i = 0; i < 26; i++) { const a = i * 2.4, r = Math.sqrt(i / 26); grains += `<ellipse cx="${(80 + Math.cos(a) * r * 42).toFixed(1)}" cy="${(72 + Math.sin(a) * r * 19).toFixed(1)}" rx="4" ry="1.700" fill="${mix(c, .5)}" transform="rotate(${i * 53} ${(80 + Math.cos(a) * r * 42).toFixed(1)} ${(72 + Math.sin(a) * r * 19).toFixed(1)})"/>`; }
    return plate + `<path d="M30 88Q36 48 80 46t50 42q-20 16-50 16T30 88Z" fill="${c}"/><path d="M30 88q20 16 50 16t50-16q-3-6-6-10-20 12-44 12T36 78q-4 4-6 10Z" fill="${mix(c, -.15)}"/>` + grains + scatter(tops?.split(','), 80, 72, 38, 17, 11, .95);
  },
  glass([c, g]) {
    const y = '<ellipse cx="80" cy="124" rx="34" ry="7" fill="#5B4A6B" opacity=".14"/>';
    return y + glass(80, 30, 26, 88, c) + `<ellipse cx="80" cy="39" rx="26" ry="5.500" fill="${mix(c, .3)}"/>` + `<path d="M92 42 104 8" stroke="var(--coral)" stroke-width="5" stroke-linecap="round"/>` + (g ? one(g.split(',')[0], 64, 32, 1.7, -20) : '');
  },
  stack([c, tops]) {
    return plate + [96, 84, 72].map(y => `<ellipse cx="80" cy="${y + 5}" rx="38" ry="13" fill="${mix(c, -.25)}"/><ellipse cx="80" cy="${y}" rx="38" ry="13" fill="${c}"/>`).join('') + `<ellipse cx="80" cy="70" rx="26" ry="7" fill="${mix(c, .35)}" opacity=".6"/>` + scatter(tops?.split(','), 80, 70, 22, 6, 6);
  },
  balls([c, n, top]) {
    const spots = [[56, 88], [84, 94], [108, 84], [70, 72], [96, 70], [82, 56]].slice(0, Math.min(+n || 4, 6));
    return plate + spots.map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="15" fill="${mix(c, -.18)}"/><circle cx="${x - 1}" cy="${y - 1.500}" r="13.500" fill="${c}"/><circle cx="${x - 5}" cy="${y - 6}" r="4" fill="${mix(c, .5)}" opacity=".7"/>${top ? one(top, x + 2, y - 3, .8, i * 50) : ''}`).join('');
  },
  muffin([c]) {
    const m = (x, y) => `<path d="M${x - 17} ${y}h34l-5 24h-24Z" fill="var(--pink)"/><path d="M${x - 10} ${y}l3 24M${x} ${y}v24M${x + 10} ${y}l-3 24" stroke="#fff" stroke-width="2" opacity=".6"/><path d="M${x - 21} ${y + 2}q-3-24 21-25 24 1 21 25-21 7-42 0Z" fill="${c}"/><circle cx="${x - 7}" cy="${y - 10}" r="2.500" fill="${mix(c, -.35)}"/><circle cx="${x + 6}" cy="${y - 13}" r="2.500" fill="${mix(c, -.35)}"/><circle cx="${x + 2}" cy="${y - 5}" r="2.500" fill="${mix(c, -.35)}"/>`;
    return plate + m(50, 70) + m(108, 70) + m(79, 82);
  },
  sandwich([c, tops]) {
    const fill = (tops ?? '').split(','), hue = { cucumber: '#8CC56A', tomato: '#E95F4C', paneer: '#FFF3D2', egg: '#F7C548', leaf: '#6DB85F', chicken: '#D98B4E', capsicum: '#E5533D', onion: '#C77BA8', corn: '#F6C93F', tofu: '#F4E8CC', cabbage: '#BFE3A1', carrot: '#F28C38', avocado: '#B9D66B' };
    return plate + `<path d="M34 96 80 42l46 54Z" fill="${mix(c, -.2)}"/><path d="M34 88 80 36l46 52Z" fill="${mix(c, .35)}" stroke="${c}" stroke-width="5" stroke-linejoin="round"/>` + fill.slice(0, 4).map((f, i) => `<rect x="33" y="${88 + i * 4.500}" width="94" height="5" rx="2.500" fill="${hue[f] ?? '#8CC56A'}"/>`).join('') + `<rect x="31" y="${88 + Math.min(4, fill.length) * 4.500}" width="98" height="10" rx="5" fill="${c}"/>`;
  },
  skewer([c, tops]) {
    const row = y => `<path d="M20 ${y}h122" stroke="#B08A5A" stroke-width="3" stroke-linecap="round"/>` + [44, 66, 88, 110].map((x, i) => i % 2 ? one((tops ?? '').split(',')[i >> 1] || 'capsicum', x, y, 1.6) : `<rect x="${x - 10}" y="${y - 9}" width="20" height="18" rx="5" fill="${c}"/><path d="M${x - 6} ${y - 5}l12 10" stroke="${mix(c, -.35)}" stroke-width="2.500"/>`).join('');
    return plate + `<g transform="rotate(-9 80 80)">${row(74)}${row(98)}</g>`;
  },
  wrap([c, tops]) {
    const w = (x, r) => `<g transform="translate(${x} 82) rotate(${r})"><rect x="-17" y="-34" width="34" height="66" rx="15" fill="${c}"/><rect x="-17" y="0" width="34" height="32" rx="13" fill="#fff"/><path d="M-17 4h34" stroke="var(--a,#B9A2F5)" stroke-width="4"/><ellipse cy="-30" rx="15" ry="8" fill="${mix(c, -.25)}"/>${scatter((tops ?? '').split(','), 0, -31, 10, 4, 4, .8)}<path d="M-9-14l4 6M5-10l5 5" stroke="${mix(c, -.25)}" stroke-width="2.500" stroke-linecap="round"/></g>`;
    return plate + w(62, -24) + w(98, 16);
  },
  slice([c, tops]) {
    const s = (x, y) => `<path d="M${x} ${y}l42-10 12 16-44 12Z" fill="${mix(c, .2)}"/><path d="M${x} ${y}l10 18v22l-10-18Z" fill="${mix(c, -.25)}"/><path d="M${x + 10} ${y + 18}l44-12v22l-44 12Z" fill="${c}"/>`;
    return plate + s(30, 62) + s(74, 74) + scatter((tops ?? '').split(','), 76, 68, 26, 7, 5, .8);
  },
  toast([c, tops]) {
    return plate + `<path d="M38 58q-8-18 14-20h56q22 2 14 20v34q0 8-8 8H46q-8 0-8-8Z" fill="#C98B4B"/><path d="M44 58q-6-13 10-14h52q16 1 10 14v30q0 6-6 6H50q-6 0-6-6Z" fill="${c}"/>` + scatter((tops ?? '').split(','), 80, 70, 26, 17, 8);
  },
  jar([colors, tops]) {
    const [a, b = a] = colors.split(',');
    return '<ellipse cx="80" cy="124" rx="36" ry="7" fill="#5B4A6B" opacity=".14"/><rect x="48" y="34" width="64" height="88" rx="16" fill="#fff" opacity=".7"/>' + `<path d="M53 92h54v14q0 11-11 11H64q-11 0-11-11Z" fill="${b}"/><path d="M53 72q14-7 27 0t27 0v22H53Z" fill="${a}"/><path d="M53 54q14 6 27 0t27 0v18q-14 7-27 0t-27 0Z" fill="${mix(b, .25)}"/><rect x="46" y="26" width="68" height="12" rx="6" fill="var(--a,#B9A2F5)"/>` + scatter((tops ?? '').split(','), 80, 52, 20, 5, 5, .9);
  },
  scatter([c]) {
    let out = '';
    for (let i = 0; i < 24; i++) { const a = i * 2.4, r = Math.sqrt((i + .5) / 24); out += `<g transform="translate(${(80 + Math.cos(a) * r * 44).toFixed(1)} ${(80 + Math.sin(a) * r * 18).toFixed(1)})"><circle r="8" fill="${mix(c, -.15)}"/><circle cx="-1" cy="-1.500" r="7" fill="${c}"/><circle cx="-3" cy="-3.500" r="2" fill="${mix(c, .6)}"/></g>`; }
    return plate + out;
  },
};
export function dish(art = 'bowl:#F2C14E:leaf', label = '') {
  const [shape, ...rest] = String(art).split(':');
  const ok = SHAPES[shape] && /#[0-9a-f]{6}/i.test(art) && !/[<>"']/.test(art);
  const body = ok ? SHAPES[shape](rest) : SHAPES.bowl(['#F2C14E', 'leaf,tomato']);
  return raw(`<svg class="dish" viewBox="0 0 160 134" ${label ? `role="img" aria-label="${label.replace(/["<>]/g, '')}"` : 'aria-hidden="true"'}>${body}</svg>`);
}
export const dishParts = { shapes: Object.keys(SHAPES), toppings: Object.keys(TOP) };
