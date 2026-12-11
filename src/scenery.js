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
  const glow = spill(0xffc15d, 0.69);
  const card = new THREE.PlaneGeometry();
  for (const side of [-1, 1]) {
    const r = PROMENADE_RADIUS + side * 46;
    const step = PROMENADE_SPAN_RAD / 96;
    for (let j = 0; j < 96; j++) {
      const a = (j + 0.5 - 48) * step;
      for (const y of [0, 0.95])
        place(brass, Math.sin(a) * r, y, PROMENADE_RADIUS - Math.cos(a) * r, step * r, 0.095, 0.17, -a);
      if (j % 2)
        place(
          glow,
          Math.sin(a - step * 0.5) * (r - side * 0.56),
          4,
          PROMENADE_RADIUS - Math.cos(a - step * 0.5) * (r - side * 0.56),
          5,
          5,
          1,
          -a,
          0,
          card,
        );
    }
  }
  // Paired triangular sails in the outer harbour. The curved causeway is always clear.
  const sail = new THREE.BufferGeometry();
  sail.setAttribute(
    'position',
    new THREE.BufferAttribute(new Float32Array([0, 0, 0, 1, 0, 0, 0.025, 1, 0]), 3),
  );
  sail.computeVertexNormals();
  const canvas = surface(0xffebc9);
  canvas.name = 'harbour sails';
  const stripe = surface(0xd45432);
  canvas.side = stripe.side = THREE.DoubleSide;
  const hull = surface(0x133344);
  for (let i = -12; i <= 12; i++) {
    const a = i * 0.112 + 0.02;
    const r = 370 + 55 * Math.sin(i * 47) ** 2;
    const heading = -a + Math.sin(i * 3.03) * 0.71;
    const s = 0.65 + 0.46 * Math.sin(i * 3.84 + 3) ** 2;
    const x = Math.sin(a) * r,
      z = PROMENADE_RADIUS - Math.cos(a) * r;
    place(hull, x, -0.56, z, 18 * s, 2.78 * s, 5.5 * s, heading, 0, topiary);
    place(bark, x, 9 * s, z, 0.2, 18 * s, 0.21);
    place(canvas, x, 2 * s, z, 7.7 * s, 15.53 * s, 1, heading, 0, sail);
    place(i % 3 ? stripe : canvas, x, 2 * s, z, 6.5 * s, 11 * s, 1, heading + Math.PI, 0, sail);
  }
  return finish();
}

// Soft falloff cards are instanced along with the fixtures. No full-frame postprocessing.
function spill(color, opacity) {
  const mat = new THREE.MeshBasicMaterial({
    color,
    transparent: true,
    opacity,
    side: THREE.DoubleSide,
    depthWrite: false,
    toneMapped: false,
  });
  if (typeof document === 'undefined') return mat;
  const c = document.createElement('canvas');
  c.width = c.height = 96;
  const ctx = c.getContext('2d');
  const falloff = ctx.createRadialGradient(48, 48, 0, 48, 48, 48);
  falloff.addColorStop(0, 'white');
  falloff.addColorStop(0.18, 'rgba(255,255,255,.58)');
  falloff.addColorStop(0.5, 'rgba(255,255,255,.18)');
  falloff.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = falloff;
  ctx.fillRect(0, 0, 96, 96);
  mat.map = new THREE.CanvasTexture(c);
  return mat;
}

// Analytic ripples in world space keep the horizon still while the visitor walks.
export function harbour(horizon) {
  return new THREE.ShaderMaterial({
    uniforms: { time: { value: 0 }, horizon, dusk: { value: 0 } },
    vertexShader: `
      varying vec3 p;
      void main(){
        p=(modelMatrix*vec4(position,1.)).xyz;
        gl_Position=projectionMatrix*viewMatrix*vec4(p,1.);
      }
    `,
    fragmentShader: `
      varying vec3 p;
      uniform vec3 horizon;
      uniform float time,dusk;
      void main(){
        vec3 viewDir=normalize(cameraPosition-p);
        vec2 q=p.xz;
        float a=sin(q.y*2.5+.51*sin(q.x*.6+time)+time*.63);
        float b=sin(q.y*4.14+q.x*.5+sin(q.y*.93+time*.8)-time*.85);
        float c=sin(dot(q,vec2(.36,.64))+time*.48);
        float wave=a*.24+b*.31+c*.45;
        float dist=length(p-cameraPosition);
        float fade=1.-smoothstep(128.,455.,dist);
        float fleck=smoothstep(.59,.97,wave)*fade;
        float fresnel=pow(1.-clamp(viewDir.y,0.,1.),4.);
        vec3 body=mix(vec3(.012,.176,.225),vec3(.008,.036,.104),dusk);
        vec3 col=body*(1.+.38*wave*fade);
        col=mix(col,horizon,.58*fresnel);
        float path=pow(max(0.,dot(viewDir.xz,vec2(.42,.907))),16.);
        col+=vec3(1.,.67,.28)*fleck*(.16+1.54*path);
        gl_FragColor=vec4(mix(col,horizon,smoothstep(280.,960.,dist)),1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
}
