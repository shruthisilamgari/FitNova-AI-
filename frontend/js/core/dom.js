/** Small templating helper. Values are escaped, so text from people, recipes or AI can never become markup. */
const esc = v => String(v).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
class Raw { constructor(s) { this.s = s; } }
/** Marks a string as trusted markup. Only ever used for the icons and drawings that ship with the app. */
export const raw = s => new Raw(s);

function nodeOf(v) {
  if (v == null || v === false || v === true || v === '') return document.createTextNode('');
  if (v instanceof Node) return v;
  if (Array.isArray(v) || v instanceof NodeList) {
    const f = document.createDocumentFragment();
    f.append(...[...v].map(nodeOf));
    return f;
  }
  if (v instanceof Raw) {
    const el = document.createElement('template');
    el.innerHTML = v.s;
    return el.content;
  }
  return document.createTextNode(String(v));
}

/** html`<button onclick=${fn} class="a ${b}">${text or nodes}</button>` returns a node. */
export function html(parts, ...values) {
  let out = '';
  const holes = [];
  parts.forEach((part, n) => {
    // Listeners travel as data-on-… so the strict security policy never sees an inline handler.
    out += part.replace(/(\s)on([a-z]+)=$/, '$1data-on-$2=');
    if (n >= values.length) return;
    const inTag = out.lastIndexOf('<') > out.lastIndexOf('>');
    if (inTag && /=$/.test(part)) out += `"h${holes.push(values[n]) - 1}"`;
    else if (inTag) out += esc(values[n] === false || values[n] == null ? '' : values[n]);
    else out += `<!--h${holes.push(values[n]) - 1}-->`;
  });
  const tpl = document.createElement('template');
  tpl.innerHTML = out.trim();
  const walker = document.createTreeWalker(tpl.content, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_COMMENT);
  const jobs = [];
  while (walker.nextNode()) {
    const n = walker.currentNode;
    if (n.nodeType === 8) {
      if (/^h\d+$/.test(n.data)) jobs.push(() => n.replaceWith(nodeOf(holes[+n.data.slice(1)])));
    } else for (const { name, value } of [...n.attributes]) {
      if (/^h\d+$/.test(value) && +value.slice(1) < holes.length) jobs.push(() => setAttr(n, name, holes[+value.slice(1)]));
    }
  }
  const refs = [];
  function setAttr(el, name, v) {
    if (name.startsWith('data-on-')) { el.removeAttribute(name); if (v) el.addEventListener(name.slice(8), v); }
    else if (name === 'ref') { el.removeAttribute(name); refs.push(() => v(el)); }
    else if (v === false || v == null) el.removeAttribute(name);
    else if (name === 'value' && el.tagName !== 'OPTION' && el.tagName !== 'BUTTON') { el.removeAttribute(name); refs.push(() => { el.value = v; }); }
    else if (name === 'checked') { el.removeAttribute(name); el.checked = !!v; }
    else el.setAttribute(name, v === true ? '' : v);
  }
  jobs.forEach(j => j());
  refs.forEach(j => j());
  const kids = tpl.content.childNodes;
  return kids.length === 1 ? kids[0] : tpl.content;
}

/** Replaces what is inside an element, keeping keyboard focus on the matching control. */
export function mount(el, node) {
  const active = el.contains(document.activeElement) ? document.activeElement : null;
  const key = active && (active.id ? `#${CSS.escape(active.id)}` : active.dataset.f ? `[data-f="${CSS.escape(active.dataset.f)}"]` : null);
  const caret = key && 'selectionStart' in active ? active.selectionStart : null;
  el.replaceChildren(nodeOf(node));
  const again = key && el.querySelector(key);
  if (again) {
    again.focus({ preventScroll: true });
    if (caret != null && again.setSelectionRange) try { again.setSelectionRange(caret, caret); } catch { /* not a text field */ }
  }
  return el;
}

/** A box that redraws itself: const box = live(() => html`…`); box.update(). */
export function live(render, tag = 'div', cls = '') {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  el.update = () => mount(el, render());
  el.update();
  return el;
}

export const $ = (sel, root = document) => root.querySelector(sel);
export const uid = () => crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`;
export const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
export function debounce(fn, ms = 300) {
  let timer;
  return (...a) => { clearTimeout(timer); timer = setTimeout(() => fn(...a), ms); };
}
