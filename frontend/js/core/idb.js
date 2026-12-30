/** A thin promise wrapper over IndexedDB: "cache" keeps recent answers, "queue" keeps changes made offline. */
let opening;
function open() {
  opening ??= new Promise((ok, no) => {
    const r = indexedDB.open('fitnova', 1);
    r.onupgradeneeded = () => {
      r.result.createObjectStore('cache');
      r.result.createObjectStore('queue', { keyPath: 'id' });
    };
    r.onsuccess = () => ok(r.result);
    r.onerror = () => no(r.error);
  });
  return opening;
}
async function run(store, mode, work) {
  const db = await open();
  return new Promise((ok, no) => {
    const tx = db.transaction(store, mode), req = work(tx.objectStore(store));
    tx.oncomplete = () => ok(req?.result);
    tx.onerror = tx.onabort = () => no(tx.error);
  });
}
export const get = (s, k) => run(s, 'readonly', o => o.get(k));
export const all = s => run(s, 'readonly', o => o.getAll());
export const put = (s, v, k) => run(s, 'readwrite', o => (k === undefined ? o.put(v) : o.put(v, k)));
export const del = (s, k) => run(s, 'readwrite', o => o.delete(k));
export const clear = s => run(s, 'readwrite', o => o.clear());
