import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import test from 'node:test';

const root = new URL('../../', import.meta.url);
const read = p => readFileSync(new URL(p, root), 'utf8');

test('every recipe drawing uses shapes and toppings that exist', () => {
  const src = read('frontend/js/core/dish.js');
  const shapes = new Set([...src.matchAll(/^ {2}(\w+)\((?:p|\[)/gm)].map(m => m[1]));
  const tops = new Set([...src.split('const TOP = {')[1].split('\n};')[0].matchAll(/(?:^|, )\s*(\w+): '</gm)].map(m => m[1]));
  const dir = 'backend/app/seed/recipes/';
  let seen = 0;
  for (const f of readdirSync(new URL(dir, root))) {
    for (const line of read(dir + f).split('\n').filter(l => l.startsWith('@ '))) {
      const art = line.split('|').at(-1).trim(), [shape, ...rest] = art.split(':');
      assert.ok(shapes.has(shape), `${art}: unknown shape`);
      const named = shape === 'round' ? rest[2] : ['scatter', 'muffin'].includes(shape) ? '' : shape === 'balls' ? rest[2] : rest[1];
      for (const name of (named ?? '').split(',').filter(Boolean)) assert.ok(tops.has(name) || name === 'none', `${art}: unknown topping ${name}`);
      seen += 1;
    }
  }
  assert.ok(seen >= 90);
});

test('every exercise has its own figure', async () => {
  const { FIGURE, figureNames } = await import('../js/core/figure.js');
  const slugs = read('backend/app/seed/exercises.txt').split('\n').filter(l => l.startsWith('@ ')).map(l => l.slice(2).split('|')[0].trim());
  assert.deepEqual(slugs.filter(s => !figureNames.includes(FIGURE[s])), []);
});
