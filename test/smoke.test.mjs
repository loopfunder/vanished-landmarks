import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import * as THREE from '../vendor/three.mjs';
import { buildTimelineLayout, PLINTH_RADIUS } from '../src/timeline.js';
import { verifyPartBundle } from '../tools/desk-check/tower-part.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));

test('vanished-landmarks index, vendored Three.js, and zero innerHTML', () => {
  const idx = JSON.parse(readFileSync(join(ROOT, 'parts/index.json'), 'utf8'));
  assert.equal(idx.counts.total, 30);
  assert.equal(idx.counts.built + idx.counts.open, 30);
  assert.equal(existsSync(join(ROOT, 'vendor/three.mjs')), true);
  for (const f of readdirSync(join(ROOT, 'src')).filter((x) => x.endsWith('.js'))) {
    const code = readFileSync(join(ROOT, 'src', f), 'utf8');
    assert.equal(/\.innerHTML\b/.test(code), false, `src/${f} must not use innerHTML`);
    const refs = [...code.matchAll(/THREE\.([A-Za-z0-9_]+)/g)].map((m) => m[1]);
    for (const sym of new Set(refs)) {
      assert.equal(sym in THREE, true, `src/${f} references missing THREE.${sym}`);
    }
  }
});

test('4D chronological timeline layout sorts eras and avoids plinth overlaps', () => {
  const idx = JSON.parse(readFileSync(join(ROOT, 'parts/index.json'), 'utf8'));
  const layout = buildTimelineLayout(idx.items);
  assert.equal(layout.ordered.length, 30);
  for (let i = 1; i < layout.ordered.length; i++) {
    assert.ok(layout.ordered[i].year >= layout.ordered[i - 1].year, 'timeline must be non-decreasing by year');
  }
  assert.equal(layout.ordered[0].year, -600);
  assert.equal(layout.ordered[layout.ordered.length - 1].year, 1985);
  assert.equal(layout.eraSpans.length, 4);

  // Verify no circular plinths collide along the curved promenade
  for (let i = 0; i < layout.ordered.length; i++) {
    for (let j = i + 1; j < layout.ordered.length; j++) {
      const a = layout.ordered[i].position;
      const b = layout.ordered[j].position;
      const dist = Math.hypot(a.x - b.x, a.z - b.z);
      assert.ok(dist > PLINTH_RADIUS * 2 + 2, `plinths ${layout.ordered[i].id} and ${layout.ordered[j].id} too close (${dist.toFixed(1)}m)`);
    }
  }
});

test('4D Time Machine UI and thumbnails contain zero towers-blender leftovers', () => {
  const forbidden = [/Walk avenues/i, /Dusk sky/i, /\bBelfry\b/i, /120 total city plots/i, /30×30m LOT/i, /ROW \d+ COL \d+/];
  const files = ['index.html', 'src/app.js', 'src/viewer3d.js', 'thumbs/slot-p001.svg', 'thumbs/slot-p002.svg', 'thumbs/slot-p003.svg'];
  for (const rel of files) {
    const text = readFileSync(join(ROOT, rel), 'utf8');
    for (const pat of forbidden) {
      assert.equal(pat.test(text), false, `${rel} must not contain ${pat}`);
    }
  }
  const thumb2 = readFileSync(join(ROOT, 'thumbs/slot-p002.svg'), 'utf8');
  assert.match(thumb2, /LANDMARK P002 · ERA ARCHIVE/);
});

test('verifyPartBundle accepts a 3-file bundle with build.py and rejects disallowed or excess files', () => {
  const spec = JSON.parse(readFileSync(join(ROOT, 'desk/items/p001.json'), 'utf8')).spec;
  const gltfText = readFileSync(join(ROOT, 'parts/p001/part.gltf'), 'utf8');
  const metaText = readFileSync(join(ROOT, 'parts/p001/part.json'), 'utf8');
  const buildPy = 'import bpy\n\ndef build():\n    pass\n';
  const baseFiles = [
    { rel: 'part.gltf', bytes: Buffer.byteLength(gltfText, 'utf8'), text: gltfText },
    { rel: 'part.json', bytes: Buffer.byteLength(metaText, 'utf8'), text: metaText },
  ];

  const accepted3 = verifyPartBundle({
    itemId: 'p001',
    spec,
    files: [...baseFiles, { rel: 'build.py', bytes: Buffer.byteLength(buildPy, 'utf8'), text: buildPy }],
  });
  assert.equal(accepted3.accepted, true, accepted3.reason);
  assert.equal(accepted3.stats.file_count, 3);

  const rejectedDisallowed = verifyPartBundle({
    itemId: 'p001',
    spec,
    files: [...baseFiles, { rel: 'evil.html', bytes: 16, text: '<html></html>\n' }],
  });
  assert.equal(rejectedDisallowed.accepted, false);
  assert.match(rejectedDisallowed.reason, /disallowed bundle file/);

  const rejectedTooMany = verifyPartBundle({
    itemId: 'p001',
    spec,
    files: [
      ...baseFiles,
      { rel: 'build.py', bytes: Buffer.byteLength(buildPy, 'utf8'), text: buildPy },
      { rel: 'extra.json', bytes: 2, text: '{}' },
    ],
  });
  assert.equal(rejectedTooMany.accepted, false);
  assert.match(rejectedTooMany.reason, /maximum allowed is 3/);
});
