const media = matchMedia('(prefers-color-scheme: dark)');
let choice = 'system';
try { choice = localStorage.getItem('fn-theme') || 'system'; } catch { /* private mode */ }
export const themeChoice = () => choice;
export const isDark = () => document.documentElement.dataset.theme === 'dark';
export function applyTheme(next) {
  choice = ['light', 'dark', 'system'].includes(next) ? next : 'system';
  const dark = choice === 'dark' || (choice === 'system' && media.matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  const tag = document.querySelector('meta[name=theme-color]');
  if (tag) tag.content = dark ? '#242237' : '#FFF9F2';
  try { localStorage.setItem('fn-theme', choice); } catch { /* private mode */ }
}
media.addEventListener('change', () => applyTheme(choice));
