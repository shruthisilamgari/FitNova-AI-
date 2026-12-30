/** The offline queue. Changes wait in IndexedDB and are sent in order, each with a key that lets the server apply it once. */
export class SyncQueue {
  /** store: {all, put, del}; send(entry) resolves to {status}; it throws when the network is unreachable. */
  constructor(store, send, onChange = () => {}) {
    Object.assign(this, { store, send, onChange, running: null, last: 0 });
  }
  async list() { return (await this.store.all()).sort((a, b) => a.at - b.at); }
  async add(entry) {
    this.last = Math.max(Date.now(), this.last + 1);  // keeps the order even within one millisecond
    await this.store.put({ ...entry, at: this.last, tries: 0, problem: null });
    await this.changed();
  }
  async drop(id) { await this.store.del(id); await this.changed(); }
  async changed() { this.onChange(await this.list()); }
  flush(again = false) {
    this.running ??= this.#work(again).finally(() => { this.running = null; });
    return this.running;
  }
  async #work(again) {
    let sent = 0;
    for (const e of await this.list()) {
      if (e.problem && !again) continue;
      let status;
      try { ({ status } = await this.send(e)); } catch { break; }  // still offline: keep everything and stop
      const done = (status >= 200 && status < 300) || (status === 404 && e.method === 'DELETE');  // already removed: the reply was lost
      if (done) { await this.store.del(e.id); sent += 1; continue; }
      if (status === 401) break;  // signed out: keep until the next sign-in
      const temporary = status === 429 || status >= 500;
      const tries = e.tries + 1;
      await this.store.put({ ...e, tries, problem: temporary && tries < 5 ? null : status });
      if (temporary) break;
    }
    await this.changed();
    return sent;
  }
}
