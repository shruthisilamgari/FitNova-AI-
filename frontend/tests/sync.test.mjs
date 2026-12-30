import test from 'node:test';
import assert from 'node:assert/strict';
import { SyncQueue } from '../js/core/sync.js';

/** A stand-in for IndexedDB, and a server that is down, refuses or answers as each test needs. */
function setup(answers = []) {
  const rows = new Map(), sent = [], seen = [];
  const store = { all: async () => [...rows.values()].map(r => ({ ...r })), put: async v => { rows.set(v.id, { ...v }); }, del: async k => { rows.delete(k); } };
  const send = async e => {
    const a = answers.length ? answers.shift() : 200;
    if (a === 'down') throw new TypeError('Failed to fetch');
    sent.push(e.id);
    return { status: a };
  };
  return { q: new SyncQueue(store, send, l => seen.push(l.length)), rows, sent, seen, answers };
}
const entry = id => ({ id, method: 'POST', path: '/water', body: { ml: 250 }, label: 'Water' });

test('changes are sent once, in the order they were made', async () => {
  const { q, rows, sent, seen } = setup();
  for (const id of ['z', 'a', 'm']) await q.add(entry(id));
  assert.equal(await q.flush(), 3);
  assert.deepEqual(sent, ['z', 'a', 'm']);
  assert.equal(rows.size, 0);
  assert.equal(seen.at(-1), 0, 'the page hears that nothing is waiting');
});
test('nothing is lost while the server cannot be reached', async () => {
  const { q, rows, sent } = setup([200, 'down']);
  for (const id of ['1', '2', '3']) await q.add(entry(id));
  assert.equal(await q.flush(), 1);
  assert.deepEqual([...rows.keys()], ['2', '3']);
  assert.equal(rows.get('2').tries, 0, 'being offline is not a failed try');
  assert.equal(await q.flush(), 2);
  assert.deepEqual(sent, ['1', '2', '3']);
});
test('two flushes at the same time share one run', async () => {
  const { q, sent } = setup();
  await q.add(entry('1'));
  await Promise.all([q.flush(), q.flush(), q.flush()]);
  assert.deepEqual(sent, ['1']);
});
test('a refused change is kept with its problem and does not block the others', async () => {
  const { q, rows, sent } = setup([422, 200]);
  await q.add(entry('bad')); await q.add(entry('good'));
  assert.equal(await q.flush(), 1);
  assert.deepEqual([...rows.keys()], ['bad']);
  assert.equal(rows.get('bad').problem, 422);
  await q.flush();
  assert.deepEqual(sent, ['bad', 'good'], 'it is not sent again by itself');
  await q.flush(true);
  assert.deepEqual(sent, ['bad', 'good', 'bad'], 'but the member can try again');
});
test('a busy server is tried later, five times at most', async () => {
  const { q, rows, sent } = setup([503, 503, 429, 500, 503]);
  await q.add(entry('1')); await q.add(entry('2'));
  await q.flush();
  assert.deepEqual(sent, ['1'], 'later changes wait, so the order is kept');
  for (let i = 0; i < 4; i++) await q.flush();
  assert.equal(rows.get('1').problem, 503);
  await q.flush();
  assert.deepEqual([...rows.keys()], ['1']);
});
test('changes wait for the next sign-in when the session has ended', async () => {
  const { q, rows } = setup([401]);
  await q.add(entry('1')); await q.add(entry('2'));
  await q.flush();
  assert.equal(rows.size, 2);
  assert.equal(rows.get('1').problem, null);
});
test('removing something that is already gone counts as done', async () => {
  const { q, rows } = setup([404, 404]);
  await q.add({ ...entry('1'), method: 'DELETE' }); await q.add(entry('2'));
  await q.flush();
  assert.deepEqual([...rows.keys()], ['2'], 'only the change to a missing item is a problem');
});
