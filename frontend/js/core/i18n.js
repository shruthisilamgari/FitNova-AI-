/**
 * English text is the key: t("Save"), t("{n} minutes", {n: 5}). Other languages come from /i18n/<code>.json.
 * A word with two meanings carries a note after ##, which is never shown: t("Advanced##level") is not the plan called Advanced.
 */
let table = {};
let code = 'en';
const TAGS = { en: 'en-IN', hi: 'hi-IN', te: 'te-IN', fr: 'fr-FR', es: 'es-ES' };
export const LANGUAGES = { en: 'English', hi: 'हिन्दी', te: 'తెలుగు', fr: 'Français', es: 'Español' };

export async function setLanguage(next) {
  code = LANGUAGES[next] ? next : 'en';
  if (code === 'en') table = {};
  else {
    try { table = await (await fetch(`/i18n/${code}.json`)).json(); } catch { table = {}; }
  }
  document.documentElement.lang = code;
  try { localStorage.setItem('fn-lang', code); } catch { /* private mode */ }
}
export const language = () => code;
export const locale = () => TAGS[code];

export function t(text, params) {
  let s = table[text] ?? String(text ?? '').replace(/##.*$/, '');
  if (params) s = String(s).replace(/\{(\w+)\}/g, (m, k) => (params[k] ?? m));
  return s;
}
/** Server messages may carry a value, for example "Lunch could not be found." They are matched by pattern. */
export const plural = (n, one, many) => t(n === 1 ? one : many, { n: num(n) });
export const num = (n, digits = 0) => new Intl.NumberFormat(locale(), { maximumFractionDigits: digits }).format(n);

export const parseDay = s => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
export const isoDay = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
export const addDays = (s, n) => { const d = parseDay(s); d.setDate(d.getDate() + n); return isoDay(d); };
export const mondayOf = s => addDays(s, -((parseDay(s).getDay() + 6) % 7));
export const day = (s, opts = { weekday: 'short', day: 'numeric', month: 'short' }) => new Intl.DateTimeFormat(locale(), opts).format(parseDay(s));
export const clock = hhmm => {
  const [h, m] = hhmm.split(':').map(Number);
  return new Intl.DateTimeFormat(locale(), { hour: 'numeric', minute: '2-digit' }).format(new Date(2000, 0, 1, h, m));
};
export const when = iso => new Intl.DateTimeFormat(locale(), { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }).format(new Date(iso));
export function duration(min) {
  const h = Math.floor(min / 60), m = min % 60;
  return h ? (m ? t('{h} h {m} min', { h: num(h), m: num(m) }) : t('{h} h', { h: num(h) })) : t('{m} min', { m: num(m) });
}
export function bytes(n) {
  for (const [size, unit] of [[1e9, 'GB'], [1e6, 'MB'], [1e3, 'KB']]) if (n >= size) return `${num(n / size, n / size < 10 ? 2 : 0)} ${unit}`;
  return `${num(n)} B`;
}
export const listOf = items => new Intl.ListFormat(locale(), { type: 'conjunction' }).format(items);

let imperial = false;
export const setUnits = units => { imperial = units === 'imperial'; };
/** Volumes are stored in ml and shown in the member's preferred units. */
export const volume = ml => (imperial ? `${num(ml / 29.5735)} fl oz` : `${num(ml)} ml`);
