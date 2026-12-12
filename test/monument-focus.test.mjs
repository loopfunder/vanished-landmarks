import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { PerspectiveCamera, Vector3 } from '../vendor/three.mjs';
import { buildTimelineLayout, modelYaw, planMonumentFocus } from '../src/timeline.js';

const index = JSON.parse(readFileSync(new URL('../parts/index.json', import.meta.url)));
const layout = buildTimelineLayout(index.items);
const up = new Vector3(0, 1, 0);

test('focused views fit rotated monuments between the maker and caption on wide and narrow screens', () => {
  for (const [width, height, caption] of [[905, 550, 72], [340, 430, 98], [270, 430, 116]]) {
    const aspect = width / height;
    for (const entry of layout.ordered.filter((item) => item.built)) {
      const topInset = 54 / height;
      const bottomInset = caption / height;
      const { min, max } = entry.geometry.bounds;
      const pose = planMonumentFocus(entry, { aspect, topInset, bottomInset });
      const { target, radius, theta, phi } = pose;
      const camera = new PerspectiveCamera(44, aspect, 0.5, 2800);
      camera.position.setFromSphericalCoords(radius, phi, theta).add(target);
      camera.lookAt(target.x, target.y, target.z);
      camera.updateMatrixWorld();
      for (const x of [min[0], max[0]]) {
        for (const y of [min[1], max[1]]) {
          for (const z of [min[2], max[2]]) {
            const p = new Vector3(x, y, z).applyAxisAngle(up, modelYaw(entry)).add(entry.position).project(camera);
            const msg = entry.id + ' at ' + width + 'px, y=' + (1 - p.y) / 2;
            assert.ok(Math.abs(p.x) < 1 && Math.abs(p.z) < 1, msg);
            assert.ok((1 - p.y) / 2 > topInset, msg);
            assert.ok((1 - p.y) / 2 < 1 - bottomInset, msg);
          }
        }
      }
    }
  }
});

test('the open face of Kowloon looks onto the promenade', () => {
  const entry = layout.byId.get('p009');
  const front = new Vector3(1, 0, 0).applyAxisAngle(up, modelYaw(entry));
  const towardPath = new Vector3(entry.spine.x - entry.position.x, 0, entry.spine.z - entry.position.z).normalize();
  assert.ok(front.dot(towardPath) > 0.99);
});
