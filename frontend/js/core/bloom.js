import { raw } from './dom.js';
/** The FitNova flower. As a logo all petals are full; as the Daily Bloom each petal fills with one part of the day. */
export const PETALS = [
  ['move', '--mint', 'Move'], ['meals', '--sky', 'Meals'], ['water', '--pink', 'Water'],
  ['challenge', '--mango', 'Challenge'], ['learn', '--lilac', 'Learn'], ['checkin', '--coral', 'Check in'],
];
const PETAL = 'M0 -13C-19 -27 -21 -58 0 -80C21 -58 19 -27 0 -13Z';

export function bloom({ values = null, label = '', animate = false, spin = false } = {}) {
  const petals = PETALS.map(([key, color], n) => {
    const v = values ? Math.min(1, values[key] ?? 0) : 1;
    // A petal grows from the centre: the filled copy is scaled, the outline always shows the full shape.
    const scale = v ? .34 + .66 * v : 0;
    return `<g transform="rotate(${n * 60})">
      ${values ? `<path d="${PETAL}" fill="var(${color})" opacity=".2"/><path d="${PETAL}" fill="none" stroke="var(${color})" stroke-width="1.500" opacity=".75"/>` : ''}
      <path d="${PETAL}" fill="var(${color})" style="transform:scale(${scale});transform-origin:0 -10px;${animate ? `animation:petal .8s ${n * 70}ms cubic-bezier(.22,.9,.3,1.2) backwards;` : ''}transition:transform .8s cubic-bezier(.22,.9,.3,1)"/>
    </g>`;
  }).join('');
  return raw(`<svg class="bloom${spin ? ' spin' : ''}" viewBox="-84 -84 168 168" ${label ? `role="img" aria-label="${label.replace(/["<]/g, '')}"` : 'aria-hidden="true"'}>${petals}<circle r="15" fill="var(--card)"/><circle r="9.500" fill="var(--text)" opacity="${values ? .16 : 0}"/>${values ? '' : '<circle r="9.500" fill="var(--mango)"/>'}</svg>`);
}
export const fullness = values => PETALS.reduce((s, [k]) => s + Math.min(1, values?.[k] ?? 0), 0) / PETALS.length;
