// Copy the browser libraries FitNova uses from node_modules into frontend/, so nothing loads from a third-party CDN.
import { cpSync, mkdirSync, writeFileSync } from 'node:fs';

const media = 'node_modules/@mediapipe/tasks-vision';
mkdirSync('frontend/vendor/mediapipe', { recursive: true });
for (const f of ['vision_bundle.mjs', 'LICENSE', 'NOTICE']) cpSync(`${media}/${f}`, `frontend/vendor/mediapipe/${f}`);
for (const f of ['vision_wasm_internal', 'vision_wasm_module_internal'])
  for (const ext of ['js', 'wasm']) cpSync(`${media}/wasm/${f}.${ext}`, `frontend/vendor/mediapipe/${f}.${ext}`);

// Only the scripts FitNova's five languages need.
const ranges = {
  latin: 'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF',
  'latin-ext': 'U+0100-0130,U+0132-0151,U+0154-02BA,U+1E00-1E9F,U+1EF2-1EFF',
  devanagari: 'U+0900-097F,U+1CD0-1CF9,U+200C-200D,U+20A8,U+20B9,U+25CC,U+A830-A839,U+A8E0-A8FF',
  telugu: 'U+0951-0952,U+0964-0965,U+0C00-0C7F,U+1CDA,U+1CF2,U+200C-200D,U+25CC',
};
const faces = [
  ['Baloo', 'baloo-2', [600, 700], ['latin', 'latin-ext', 'devanagari']],
  ['Baloo', 'baloo-tammudu-2', [600, 700], ['telugu']],
  ['Hind', 'hind', [400, 600], ['latin', 'latin-ext', 'devanagari']],
  ['Hind', 'hind-guntur', [400, 600], ['telugu']],
];
mkdirSync('frontend/assets/fonts', { recursive: true });
let css = '/* Written by scripts/vendor.mjs. Baloo 2, Baloo Tammudu 2, Hind and Hind Guntur use the SIL Open Font License. */\n';
for (const [family, pkg, weights, scripts] of faces)
  for (const w of weights)
    for (const s of scripts) {
      const file = `${pkg}-${s}-${w}-normal.woff2`;
      cpSync(`node_modules/@fontsource/${pkg}/files/${file}`, `frontend/assets/fonts/${file}`);
      css += `@font-face{font-family:"${family}";font-weight:${w};font-display:swap;src:url(/assets/fonts/${file}) format("woff2");unicode-range:${ranges[s]}}\n`;
    }
writeFileSync('frontend/css/fonts.css', css);
console.log('Browser libraries copied.');
