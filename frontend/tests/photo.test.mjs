import assert from 'node:assert/strict';
import { test } from 'node:test';
import { fit, smaller } from '../js/core/photo.js';

test('a large photo is scaled to 2048 on its longer side and small ones keep their size', () => {
  assert.deepEqual(fit(4032, 3024), [2048, 1536]);
  assert.deepEqual(fit(3024, 4032), [1536, 2048]);
  assert.deepEqual(fit(800, 600), [800, 600]);
  assert.deepEqual(fit(20000, 2), [2048, 1]);
});

test('small pictures and files the browser cannot open are sent as they are', async () => {
  const small = new File(['x'], 'a.jpg', { type: 'image/jpeg' }), odd = new File(['x'], 'a.heic', { type: 'image/heic' });
  assert.equal(await smaller(small), small);
  assert.equal(await smaller(odd), odd);
});
