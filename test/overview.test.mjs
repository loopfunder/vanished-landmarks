import test from 'node:test';
import assert from 'node:assert/strict';
import { arcFramePoints, planOverview } from '../src/timeline.js';

// Projects world points through an orbit camera (target, radius, theta, phi), as the viewer places it.
function project(points, { target, radius, theta, phi }, fovDeg, aspect) {
  const cam = {
    x: target.x + radius * Math.sin(phi) * Math.sin(theta),
    y: target.y + radius * Math.cos(phi),
    z: target.z + radius * Math.sin(phi) * Math.cos(theta),
  };
  let f = { x: target.x - cam.x, y: target.y - cam.y, z: target.z - cam.z };
  const fl = Math.hypot(f.x, f.y, f.z);
  f = { x: f.x / fl, y: f.y / fl, z: f.z / fl };
  let r = { x: -f.z, y: 0, z: f.x };
  const rl = Math.hypot(r.x, r.z);
  r = { x: r.x / rl, y: 0, z: r.z / rl };
  const u = { x: r.y * f.z - r.z * f.y, y: r.z * f.x - r.x * f.z, z: r.x * f.y - r.y * f.x };
  const ty = Math.tan((fovDeg * Math.PI) / 360);
  const tx = ty * aspect;
  return points.map((p) => {
    const v = { x: p.x - cam.x, y: p.y - cam.y, z: p.z - cam.z };
    const depth = v.x * f.x + v.y * f.y + v.z * f.z;
    return {
      x: (v.x * r.x + v.y * r.y + v.z * r.z) / (depth * tx),
      y: (v.x * u.x + v.y * u.y + v.z * u.z) / (depth * ty),
      depth,
    };
  });
}

test('the arc frame covers both ends of the promenade and its outer plinths', () => {
  const pts = arcFramePoints();
  const xs = pts.map((p) => p.x);
  assert.ok(Math.min(...xs) < -260 && Math.max(...xs) > 260, `x span ${Math.min(...xs)}..${Math.max(...xs)}`);
});

test('portrait overview fits the whole arc on a phone', () => {
  const pts = arcFramePoints();
  for (const aspect of [390 / 430, 0.79, 0.6, 0.46]) {
    const plan = planOverview({ aspect, fovDeg: 44 });
    const ndc = project(pts, plan, 44, aspect);
    for (const p of ndc) {
      assert.ok(p.depth > 0, 'in front of the camera');
      assert.ok(Math.abs(p.x) <= 1 && Math.abs(p.y) <= 1, `aspect ${aspect.toFixed(2)}: point at (${p.x.toFixed(2)}, ${p.y.toFixed(2)})`);
    }
    // Centred: the arc is not pushed against one side.
    const xs = ndc.map((p) => p.x);
    assert.ok(Math.abs(Math.max(...xs) + Math.min(...xs)) < 0.1);
  }
});

test('portrait overview keeps the arc clear of a caption covering the bottom of the canvas', () => {
  const pts = arcFramePoints();
  for (const aspect of [0.79, 0.6]) {
    const plan = planOverview({ aspect, fovDeg: 44, bottomInset: 0.32 });
    const ndc = project(pts, plan, 44, aspect);
    for (const p of ndc) {
      assert.ok(Math.abs(p.x) <= 1 && p.y <= 1, `aspect ${aspect}: (${p.x.toFixed(2)}, ${p.y.toFixed(2)}) off the canvas`);
      assert.ok(p.y >= -1 + 2 * 0.32 - 1e-9, `aspect ${aspect}: (${p.x.toFixed(2)}, ${p.y.toFixed(2)}) behind the caption`);
    }
  }
});

test('the landscape overview keeps its existing composition', () => {
  const plan = planOverview({ aspect: 1440 / 720, fovDeg: 44 });
  assert.deepEqual(plan.target, { x: 0, y: 8, z: 95 });
  assert.equal(plan.radius, 420);
  assert.equal(plan.phi, 1.04);
  assert.equal(plan.theta, 0.02);
});
