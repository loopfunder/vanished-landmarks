import * as THREE from '../vendor/three.mjs';
import { PROMENADE_RADIUS, PROMENADE_SPAN_RAD } from './timeline.js';
// Batch repeated details by material and geometry. Dimensions and pivots are in metres.
function atelier() {
  const root = new THREE.Group();
  const batches = new Map();
  const transform = new THREE.Object3D();
  const cube = new THREE.BoxGeometry();
  function place(material, x, y, z, w, h, d, yaw = 0, roll = 0, geometry = cube, pitch = 0) {
    if (!batches.has(material)) batches.set(material, new Map());
    const shapes = batches.get(material);
    if (!shapes.has(geometry)) shapes.set(geometry, []);
    transform.position.set(x, y, z);
    transform.rotation.set(pitch, yaw, roll, 'YXZ');
    transform.scale.set(w, h, d);
    transform.updateMatrix();
    shapes.get(geometry).push(transform.matrix.clone());
  }
  function finish() {
    for (const [mat, shapes] of batches) {
      for (const [geo, matrices] of shapes) {
        const batch = new THREE.InstancedMesh(geo, mat, matrices.length);
        matrices.forEach((matrix, index) => batch.setMatrixAt(index, matrix));
        batch.receiveShadow = !mat.isMeshBasicMaterial;
        batch.castShadow = !!mat.userData.casts;
        root.add(batch);
      }
    }
    return root;
  }
  const surface = (color, metalness = 0.06, roughness = 0.68, casts = false) =>
    new THREE.MeshStandardMaterial({ color, metalness, roughness, userData: { casts } });
  const luminous = (color) => new THREE.MeshBasicMaterial({ color, toneMapped: false });
  return { root, place, finish, surface, luminous };
}

export function buildScenery() {
  const { place, finish, surface, luminous } = atelier();
  const foliage = [0x204338, 0x325439, 0x475b31, 0x516239].map((c) => surface(c, 0.02, 0.77, true));
  const pale = surface(0xc69966);
  const bark = surface(0x5c3926);
  const brass = surface(0xbb894d, 0.58, 0.32);
  const fire = luminous(0xffdfa1);
  const topiary = new THREE.SphereGeometry(0.5, 9, 7);
  // Double cypress allée on the outer balustrades, with intervals between the monuments.
  for (const side of [-1, 1]) {
    const radius = PROMENADE_RADIUS + side * 46;
    for (let j = 0; j <= 96; j++) {
      const a = (j / 96 - 0.5) * PROMENADE_SPAN_RAD;
      const x = Math.sin(a) * radius,
        z = PROMENADE_RADIUS - Math.cos(a) * radius;
      place(pale, x, 0.2, z, 1.2, 2, 1.2, -a);
      place(brass, x, 1.21, z, 1.32, 0.1, 1.32, -a);
      if (j % 2 === 0) {
        const h = 8 + Math.cos(j * 29) * 2.4;
        place(bark, x, 2, z, 0.56, 4, 0.56);
        for (let i = 0; i < 4; i++)
          place(
            foliage[(j + i) % 4],
            x + 0.3 * Math.sin(i * 5),
            h * (0.5 + i * 0.12),
            z + 0.29 * Math.cos(i * 5),
            3 - i * 0.48,
            h * 0.56,
            3.2 - i * 0.44,
            j,
            0.07,
            topiary,
          );
      } else {
        place(brass, x, 2.45, z, 0.16, 2.48, 0.16);
        place(fire, x, 4, z, 0.92, 1.18, 0.92, 0, 0, topiary);
      }
    }
  }
  return finish();
}
