/* Runs before first paint so the saved theme never flashes. */
(function () {
  var want = 'system', lang = 'en';
  try { want = localStorage.getItem('fn-theme') || 'system'; lang = localStorage.getItem('fn-lang') || 'en'; } catch (e) { /* private mode */ }
  var dark = want === 'dark' || (want === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.documentElement.lang = lang;
  document.querySelector('meta[name=theme-color]').content = dark ? '#242237' : '#FFF9F2';
})();
