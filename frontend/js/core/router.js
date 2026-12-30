/** History routing. Routes are [pattern, loader, options]; a page module's default export receives a context and returns a node. */
let routes = [], show, before = () => null, turn = 0, leaving = [];
export const here = () => location.pathname + location.search;
function match(path) {
  for (const [pattern, load, opts = {}] of routes) {
    const keys = [], re = new RegExp(`^${pattern.replace(/:(\w+)/g, (_, k) => { keys.push(k); return '([^/]+)'; })}/?$`);
    const m = re.exec(path);
    if (m) return { pattern, load, opts, params: Object.fromEntries(keys.map((k, i) => [k, decodeURIComponent(m[i + 1])])) };
  }
  return null;
}
export async function render() {
  const mine = ++turn, hit = match(location.pathname);
  leaving.splice(0).forEach(fn => fn());
  const elsewhere = before(hit);
  if (elsewhere) { go(elsewhere, { replace: true }); return; }
  const query = new URLSearchParams(location.search);
  const ctx = { params: hit?.params ?? {}, query, onLeave: fn => (mine === turn ? leaving.push(fn) : fn()), live: () => mine === turn };
  await show(hit, ctx, () => mine === turn);
}
export function go(to, { replace = false } = {}) {
  if (to !== here()) history[replace ? 'replaceState' : 'pushState']({}, '', to);
  return render();
}
/** Changes the address without loading the page again, for example when a filter changes. */
export const setQuery = params => {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null && v !== false));
  history.replaceState({}, '', location.pathname + (q.size ? `?${q}` : ''));
};
export function start(config) {
  ({ routes, show, before } = config);
  addEventListener('popstate', render);
  document.addEventListener('click', e => {
    const a = e.target.closest?.('a[href]');
    if (!a || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || a.target || a.hasAttribute('download')) return;
    const url = new URL(a.href);
    if (url.origin !== location.origin || url.pathname.startsWith('/api/')) return;
    e.preventDefault();
    a.closest('dialog')?.close();
    go(url.pathname + url.search);
  });
  return render();
}
