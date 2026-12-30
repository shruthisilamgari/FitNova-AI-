import test from 'node:test';
import assert from 'node:assert/strict';
import { P, MOVES, STATUS, assess, Tracker, angle, lean, tilt } from '../js/core/pose.js';

/** Builds 33 points from a few named ones; anything not given sits at the hip, clearly seen. */
function figure(points, visibility = .95) {
  const hip = points.hipL ?? { x: .5, y: .5 };
  const out = Array.from({ length: 33 }, () => ({ ...hip, visibility }));
  for (const [k, [x, y]] of Object.entries(points)) out[P[k]] = { x, y, visibility };
  return out;
}
const both = o => Object.fromEntries(Object.entries(o).flatMap(([k, [x, y]]) => [[`${k}L`, [x, y]], [`${k}R`, [x + .01, y]]]));
const sideFace = { nose: [.56, .12], earL: [.5, .12], earR: [.5, .12] };
const standing = figure({ ...sideFace, ...both({ sh: [.5, .25], hip: [.5, .5], kn: [.5, .7], an: [.5, .9], he: [.49, .92], to: [.56, .92] }) });
const low = lean0 => figure({ ...sideFace, ...both({ sh: [.38 + lean0, .42], hip: [.36, .67], kn: [.52, .7], an: [.5, .9], he: [.49, .92], to: [.56, .92] }) });

test('angles are measured in degrees', () => {
  assert.equal(Math.round(angle({ x: 0, y: 1 }, { x: 0, y: 0 }, { x: 1, y: 0 })), 90);
  assert.equal(Math.round(lean({ x: 0, y: 1 }, { x: 1, y: 0 })), 45);
  assert.equal(Math.round(tilt({ x: 1, y: 0 }, { x: 0, y: 0 })), 0);
});
test('squats are counted once per full movement', () => {
  const t = new Tracker('squat');
  let now = 0;
  for (let rep = 0; rep < 3; rep += 1) for (const f of [standing, low(.06), low(.06), standing]) for (let i = 0; i < 6; i += 1) t.add(f, 1, now += 60);
  assert.equal(t.reps, 3);
  assert.equal(t.summary().enough, true);
  assert.deepEqual(t.summary().tips, []);
});
test('leaning far forward in a squat is noticed', () => {
  const r = assess('squat', low(.42));
  assert.equal(r.status, 'posture');
  assert.ok(r.faults.includes('chest'));
});
test('a body that is hard to see is never judged', () => {
  assert.equal(assess('squat', null).status, 'visibility');
  assert.equal(assess('squat', figure({ hipL: [.5, .5] }, .3)).status, 'visibility');
  assert.equal(assess('squat', standing.map(p => ({ ...p, visibility: .58 }))).status, 'unsure');
  assert.equal(assess('squat', standing.map(p => ({ ...p, x: p.x + .9 }))).status, 'visibility');
});
test('facing the wrong way asks to turn instead of guessing', () => {
  const front = figure({ nose: [.5, .1], earL: [.53, .1], earR: [.47, .1], shL: [.62, .25], shR: [.38, .25], hipL: [.56, .5], hipR: [.44, .5], knL: [.56, .7], knR: [.44, .7], anL: [.56, .9], anR: [.44, .9] });
  assert.equal(assess('squat', front).status, 'position');
  assert.equal(assess('mountain', front).status, 'aligned');
  assert.equal(assess('mountain', standing).status, 'position');
  assert.equal(assess('tree', front).status, 'position');
});
test('a plank is timed, and sagging or lifted hips are told apart', () => {
  const plank = hip => figure({ nose: [.08, .5], earL: [.12, .48], earR: [.12, .48], ...both({ sh: [.2, .55], hip: [.5, hip], kn: [.7, .64], an: [.88, .7] }) });
  assert.equal(assess('plank', plank(.625)).status, 'aligned');
  assert.deepEqual(assess('plank', plank(.70)).faults, ['low']);
  assert.deepEqual(assess('plank', plank(.52)).faults, ['high']);
  assert.equal(assess('plank', standing).status, 'position');
  const t = new Tracker('plank');
  for (let now = 0; now <= 5000; now += 100) t.add(plank(.625), 1, now);
  assert.equal(t.summary().seconds, 5);
});
test('one odd picture does not change the message', () => {
  const t = new Tracker('squat');
  for (let i = 0; i < 8; i += 1) t.add(standing, 1, i * 50);
  assert.equal(t.add(null, 1, 450).status, 'aligned');
});
test('every movement is complete', () => {
  for (const [id, m] of Object.entries(MOVES)) {
    assert.ok(m.name && m.slug && ['side', 'front'].includes(m.view) && (m.reps || (m.hold && m.ready)), id);
    assert.equal(new Set(m.faults.map(f => f[0])).size, m.faults.length, id);
  }
  assert.deepEqual(Object.keys(STATUS), ['aligned', 'posture', 'position', 'visibility', 'unsure']);
});
